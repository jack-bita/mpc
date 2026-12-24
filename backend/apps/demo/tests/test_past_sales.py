"""apps/demo/tests/test_past_sales.py — the demo's past sales, before any is saved (DATA-9): who sold what, and when,
worked out from the dates alone (apps/demo/past_sales.py), so these need no database and can ask about years of
mornings.

Each rule is worked out here again another way, from the taps and the goods themselves, never by the module's own
helpers: a sale by someone who had gone home, or of a bag the shelf didn't hold, would make two of the demo's pages
disagree, and a visitor would see it before we did.

A demo made on the last day of a month holds every earlier morning of that month too, as a day keeps its sales
(test_a_day_keeps_its_sales_from_one_morning_to_the_next). So the month ends of three years, 28 to 61 days each, stand
for every morning in them; only who sold moves with the morning, so that rule is asked on each day of two months too.
"""

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import cache
from zoneinfo import ZoneInfo

import pytest

from apps.demo import services
from apps.demo.goods import goods_arrivals
from apps.demo.past_sales import PastSale, past_sales
from apps.demo.products import DEMO_PRODUCTS
from apps.staffpay.models import ClockKind

ARUSHA = ZoneInfo("Africa/Dar_es_Salaam")
MONTH_ENDS = [date(year, month, 1) - timedelta(days=1) for year in (2026, 2027, 2028) for month in range(1, 13)]
# Every morning of two months, for the rule that moves with the morning: 1 November to 31 December 2026.
MORNINGS = [date(2026, 11, 1) + timedelta(days=n) for n in range(61)]

PRICED = {
    (item.name, unit.name): (Decimal(unit.retail), Decimal(unit.factor), unit.is_weighed)
    for item in DEMO_PRODUCTS
    for unit in item.units
    if unit.retail is not None
}


@pytest.fixture(autouse=True)
def the_whole_span(from_last_month: None) -> None:
    # The demo's own first day, the 1st of last month, which conftest.py takes away from the tests that build the shop.
    pass


@cache
def sold_by(today: date) -> list[PastSale]:
    # The sales a demo made on the morning of `today` holds, as the seed works them out. Worked out once a morning for
    # all the tests here, which only read them, and every one of which has the whole span.
    first_day = services._history_starts(today)
    return past_sales(services._shifts(services._demo_taps(today, ARUSHA)), goods_arrivals(first_day, today))


def at_the_shop(today: date) -> dict[tuple[str, date], tuple[datetime, datetime]]:
    # Who was in, by their taps, read here from the taps: from Ingia to Toka, or to closing with no Toka.
    came: dict[tuple[str, date], datetime] = {}
    left: dict[tuple[str, date], datetime] = {}
    for tap in services._demo_taps(today, ARUSHA):
        (came if tap.kind == ClockKind.IN else left)[tap.person.display_name, tap.at.date()] = tap.at
    return {
        (name, day): (at, left.get((name, day), datetime.combine(day, time(18, 40), tzinfo=ARUSHA)))
        for (name, day), at in came.items()
    }


@pytest.mark.parametrize("mornings", [MONTH_ENDS, MORNINGS], ids=["month ends", "every morning"])
def test_a_past_sale_is_made_by_someone_at_work(mornings: list[date]) -> None:
    # Asha on Dawa and Baraka on Vyakula while they are in; Meneja for whoever is late, absent or gone home, and only
    # then. So Mauzo never says that Baraka sold on a day Mahudhurio says he was absent.
    by_meneja: Counter[str] = Counter()
    for today in mornings:
        shop = at_the_shop(today)
        for sale in sold_by(today):
            came_and_left = {name: shop.get((name, sale.at.date())) for name in ("Asha", "Baraka", "Meneja")}
            at_work = {name for name, day in came_and_left.items() if day is not None and day[0] < sale.at < day[1]}
            own = {"D": "Asha", "F": "Baraka"}[sale.side]
            assert sale.seller in at_work, (today, sale)
            assert sale.seller == (own if own in at_work else "Meneja"), (today, sale)
            by_meneja[sale.side] += sale.seller == "Meneja"
    # Both happen: a rule nothing ever meets would prove nothing.
    assert by_meneja["D"] > 0
    assert by_meneja["F"] > 0


def test_meneja_sells_on_vyakula_the_day_baraka_was_absent() -> None:
    # Jack's own example, on 24 December 2026: Baraka's absent days are Thursday 5 November, the month's 4th working
    # day, and Friday 11 December, the 11th before today.
    sellers = defaultdict(set)
    for sale in sold_by(date(2026, 12, 24)):
        sellers[sale.at.date(), sale.side].add(sale.seller)

    assert sellers[date(2026, 11, 5), "F"] == {"Meneja"}
    assert sellers[date(2026, 12, 11), "F"] == {"Meneja"}
    assert sellers[date(2026, 12, 10), "F"] == {"Baraka"}


def test_both_sides_sell_on_every_working_day_and_never_today() -> None:
    # Monday to Saturday from the 1st of last month to yesterday, each with its three to six sales a side, or one more
    # on a Saturday. Sundays the shop is closed, and the day the demo is made is its visitors': a sale dated later than
    # the moment it is made would sit above theirs on Mauzo.
    for today in MONTH_ENDS:
        first_day = services._history_starts(today)
        days = [first_day + timedelta(days=n) for n in range((today - first_day).days)]
        sales = Counter((sale.at.date(), sale.side) for sale in sold_by(today))
        for side, (fewest, most) in {"D": (3, 5), "F": (4, 6)}.items():
            assert [day for day in days if sales[day, side]] == [day for day in days if day.weekday() != 6], today
            for day in days:
                if day.weekday() != 6:
                    more = 1 if day.weekday() == 5 else 0
                    assert fewest + more <= sales[day, side] <= most + more, (today, day)
        assert {day for day, _side in sales} <= set(days), today
        # Every sale is one more push at each reset, so their number has a top (DATA-9's card).
        assert sum(sales.values()) <= 520, today


def test_past_sales_sell_only_what_is_for_sale() -> None:
    # What the counter could sell that day: one to three different products of its own side, at the list price, whole
    # unless weighed, in whole shillings; never one that tracks lots, which waits for SALE-8. And over the months every
    # product that can be sold is.
    side_of = {item.name: item.sides for item in DEMO_PRODUCTS}
    with_lots = {item.name for item in DEMO_PRODUCTS if item.tracks_batches}
    sold = set()
    for today in MONTH_ENDS:
        for sale in sold_by(today):
            names = [line.product for line in sale.lines]
            assert 1 <= len(names) == len(set(names)) <= 3, sale
            for line in sale.lines:
                price, _factor, weighed = PRICED[line.product, line.unit]
                assert sale.side in side_of[line.product], sale
                assert line.product not in with_lots, sale
                assert line.price == price, sale
                assert line.quantity > 0, sale
                assert weighed or line.quantity == int(line.quantity), sale
                assert line.quantity * line.price == int(line.quantity * line.price), sale
                sold.add((sale.side, line.product))
    for_sale = {(side, name) for name, _unit in PRICED if name not in with_lots for side in side_of[name]}
    assert sold == for_sale


def shelves_each_evening(today: date) -> Iterator[tuple[date, dict[tuple[str, str], Decimal]]]:
    # What each shelf holds after each day's last sale, by adding up the goods and taking off the sales, one by one. It
    # is what the next morning's demo opens with. It fails at the very sale that takes more than the shelf holds.
    shelf: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    first_day = services._history_starts(today)
    came, sold = defaultdict(list), defaultdict(list)
    for arrival in goods_arrivals(first_day, today):
        came[arrival.day].append(arrival)
    for sale in sold_by(today):
        sold[sale.at.date()].append(sale)
    for day in (first_day + timedelta(days=n) for n in range((today - first_day).days)):
        for arrival in came[day]:
            shelf[arrival.side, arrival.product] += arrival.quantity
        for sale in sold[day]:
            for line in sale.lines:
                shelf[sale.side, line.product] -= line.quantity * PRICED[line.product, line.unit][1]
                assert shelf[sale.side, line.product] >= 0, (today, sale)
        yield day, shelf


def test_no_shelf_is_ever_below_zero_or_empty() -> None:
    # The goods and the sales together: no sale takes more than its shelf holds, and on any morning every product with a
    # kipimo has goods, so Uza never opens on a "Mzigo" of 0. Amitraz has three bottles at least: the browser test of
    # the offline sale sells two of them (frontend/e2e/sale-offline.spec.ts).
    on_shelves = {(side, item.name) for item in DEMO_PRODUCTS if item.units for side in item.sides}
    for today in MONTH_ENDS:
        for day, shelf in shelves_each_evening(today):
            assert set(shelf) == on_shelves, day
            assert min(shelf.values()) > 0, (day, shelf)
            assert shelf["D", "Amitraz 12.5% 100 ml"] >= 3 * Decimal("0.1"), day


def test_the_goods_are_enough_for_every_customer() -> None:
    # Nothing a customer asks for is ever left out because the shelf runs short: with a hundred times the goods, the
    # same sales. So a day's sales come from its own date alone, whatever the days before it. And the goods' sizes
    # (DEMO_GOODS) keep step with what customers want (WANTED): a card that adds to one is told here to add to the
    # other.
    for today in MONTH_ENDS:
        arrivals = goods_arrivals(services._history_starts(today), today)
        plenty = [replace(arrival, quantity=100 * arrival.quantity) for arrival in arrivals]
        shifts = services._shifts(services._demo_taps(today, ARUSHA))
        assert sold_by(today) == past_sales(shifts, plenty), today


def test_a_day_keeps_its_sales_from_one_morning_to_the_next() -> None:
    # A visitor who saw 23 December's total sees the same on every later morning, whoever sold: only yesterday's sales
    # are new. Who sold may change, as the odd days are counted back from yesterday.
    def what_was_sold(today: date, since: date) -> list[tuple[object, ...]]:
        return [(sale.at, sale.side, sale.lines) for sale in sold_by(today) if sale.at.date() >= since]

    # Each morning of two months, and each 1st of three years, when the demo's first day moves a month on: the month
    # gone by keeps its sales, though its shelves start full again (the review: December's changed on 1 January).
    for today in [*MORNINGS, *(end + timedelta(days=1) for end in MONTH_ENDS)]:
        since = services._history_starts(today)
        yesterdays = what_was_sold(today - timedelta(days=1), since)
        assert yesterdays, today
        assert what_was_sold(today, since)[: len(yesterdays)] == yesterdays, today
    # And the same morning always gives the same sales, sellers and all: worked out afresh, not the copy kept above.
    assert sold_by.__wrapped__(date(2026, 12, 24)) == sold_by(date(2026, 12, 24))
