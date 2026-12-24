"""apps/demo/past_sales.py — what the demo shop sold on the days before today (DATA-9): each sale's moment, side, seller
and products, worked out from the taps and the goods alone. It saves nothing: the seed sends these to the server as a
laptop sends its sales (apps/demo/services.py).

    who is in      Asha 07:21–18:52 on Dawa · Baraka 09:10–18:45 on Vyakula · Meneja 07:14–19:01 on both
    08:20 Vyakula  Baraka isn't in yet   → Meneja sells 2 bags of pumba
    11:30 Dawa     Asha                  → 1 bottle of Amitraz

So *Mauzo* (SALE-17) has months and days to show a visitor. The rules a real shop's day can't break hold here by the way
a sale is made, not by luck (test_past_sales.py proves each, over three years of dates):
  - only someone at work at that moment sells: the side's own seller, or while they are out whoever works on every side;
  - nothing leaves a shelf that doesn't hold it: the goods that came (apps/demo/goods.py) are enough for every sale;
  - no medicine that tracks lots, as the counter can't sell one before SALE-8, and nothing without a price;
  - no sale on a day with no taps: Sundays, and the day the demo is made, whose sales are its visitors' own.

A day's sales are drawn from that day's own fixed seed and nothing else, so every reset makes the same ones, and a day
keeps its sales from one morning to the next, a month's end included, when the demo's first day moves on and its shelves
start full again: a visitor who saw 315,300 on 23 December sees it on every later morning. Who sold them may change,
as the days somebody is late or absent are counted back from yesterday (DemoPerson.odd_days).

Made up, as everything on the demo is (rule 10): no real shop's sales, and the prices are the demo's own list
(apps/demo/products.py). Always the list price, as bargaining is SALE-5's.
"""

import random
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from apps.demo.goods import Arrival
from apps.demo.products import DEMO_PRODUCTS, DemoProduct, DemoUnit


@dataclass(frozen=True)
class Shift:
    # One person's day at the shop, by the laptop's clock in the shop's zone: from their Ingia to their Toka. `side`:
    # the letter of the one side they sell on, None for every side, as a manager's is.
    person: str
    side: str | None
    came: datetime
    left: datetime

    def covers(self, moment: datetime) -> bool:
        return self.came <= moment <= self.left


@dataclass(frozen=True)
class Wanted:
    # What customers ask for: a product's kipimo, how often beside the others of its side, and at most how many of it
    # one customer takes, from `fewest` up.
    product: str
    unit: str
    how_often: int
    most: int
    fewest: int = 1


# What each side's customers buy, by the names in DEMO_PRODUCTS. Left out: the five that track lots, the dog's soap (no
# price) and molasses (no kipimo). Pumba leads, as its bags lead the goods (DEMO_GOODS): the two lists are sized
# together, so a week's goods are about a week's sales.
WANTED: dict[str, tuple[Wanted, ...]] = {
    "D": (
        Wanted("Amitraz 12.5% 100 ml", "Chupa 100 ml", 6, 2),
        Wanted("Cypermethrin pour-on 500 ml", "Chupa 500 ml", 3, 1),
        Wanted("Levamisole vidonge", "Pakiti ya 10", 3, 2),
        Wanted("Levamisole vidonge", "Kidonge", 2, 6, fewest=2),
        Wanted("Vitamini ya kuku 100 g", "Pakiti 100 g", 5, 3),
        Wanted("Sindano 10 ml", "Kipande", 6, 5),
        Wanted("Pampu ya kunyunyizia 16 L", "Kipande", 1, 1),
        Wanted("Chumvi ya madini", "Kipande 2 kg", 3, 2),
    ),
    "F": (
        Wanted("Pumba ya mahindi", "Mfuko 50 kg", 6, 2),
        Wanted("Pumba ya mahindi", "Kilo", 8, 15, fewest=2),
        Wanted("Layers mash", "Mfuko 70 kg", 2, 1),
        Wanted("Layers mash", "Kilo", 6, 10, fewest=2),
        Wanted("Broiler starter", "Mfuko 50 kg", 1, 1),
        Wanted("Growers mash", "Mfuko 70 kg", 1, 1),
        Wanted("Dairy meal", "Mfuko 70 kg", 1, 2),
        Wanted("Mashudu ya alizeti", "Mfuko 50 kg", 1, 2),
        Wanted("Mashudu ya alizeti", "Kilo", 4, 10, fewest=2),
        Wanted("Unga wa mifupa", "Kilo", 5, 5),
        Wanted("Dagaa wa kuku", "Kilo", 6, 5),
        Wanted("Chokaa ya mifugo", "Mfuko 50 kg", 1, 1),
        Wanted("Chumvi ya madini", "Kipande 2 kg", 3, 3),
    ),
}

# How many sales a side makes on a day, from the fewest to the most: some four on Dawa and five on Vyakula. Few, as each
# goes through the push on its own at every reset (DATA-9's card). A Saturday brings one more to each side.
SALES_A_DAY = {"D": (3, 5), "F": (4, 6)}
SATURDAY = 5
MORE_ON_SATURDAY = 1
# How many different products one customer takes: most often one.
PRODUCTS_A_SALE = (1, 1, 1, 2, 2, 3)

# When customers come, by the shop's clock: from 08:00, a little after the shop opens, until 18:29, before it closes at
# 18:40. The manager is in all that time, so a sale always has someone to make it.
FIRST_CUSTOMER = time(8, 0)
MINUTES_OPEN = 10 * 60 + 30

# The fixed seed each day's draws start from, with the day's own date. Any number does; changing it changes every sale.
SALES_SEED = 9


@dataclass(frozen=True)
class SoldLine:
    # One product on a sale: which kipimo of it, how many, and the price of one, today's list price.
    product: str
    unit: str
    quantity: Decimal
    price: Decimal


@dataclass(frozen=True)
class PastSale:
    at: datetime
    side: str
    seller: str
    lines: tuple[SoldLine, ...]


def past_sales(shifts: Sequence[Shift], arrivals: Iterable[Arrival]) -> list[PastSale]:
    """Every sale of the days in `shifts`, on both sides, the earliest first. `arrivals`: the goods that came
    (goods_arrivals), which each sale takes from. The same shifts and goods always give the same sales."""
    in_that_day: dict[date, list[Shift]] = defaultdict(list)
    for shift in shifts:
        in_that_day[shift.came.date()].append(shift)
    # What each side's shelf holds of each product, in its base unit, as the days go by.
    shelf: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    coming = sorted(arrivals, key=lambda arrival: arrival.day)
    sales: list[PastSale] = []
    for day in sorted(in_that_day):
        # The goods up to this morning first: they come before the day's first customer (GOODS_COME_AT).
        while coming and coming[0].day <= day:
            arrival = coming.pop(0)
            shelf[arrival.side, arrival.product] += arrival.quantity
        # A seed of the day's own, and baskets drawn without a look at the shelf, so a day's sales never depend on the
        # days before it.
        draws = random.Random(f"{SALES_SEED} {day.isoformat()}")
        for moment, side in _customers(day, draws, in_that_day[day][0].came):
            # Drawn before asking who is in, so a customer nobody is there to serve never moves the next one's draws.
            wanted = _basket(side, draws)
            # And drawn before asking the shelf. A thing it can't spare is left out, whole, so no shelf goes below 0
            # whatever the dates; but the goods are sized so that none ever is, or a day would change once the days
            # before it did (the review; test_the_goods_are_enough_for_every_customer).
            lines = tuple(line for line in wanted if _spares(side, line, shelf))
            seller = _who_sells(in_that_day[day], side, moment)
            if seller is None or not lines:
                continue
            for line in lines:
                shelf[side, line.product] -= line.quantity * _size(line.product, line.unit)
            sales.append(PastSale(moment, side, seller, lines))
    return sales


def _customers(day: date, draws: random.Random, that_morning: datetime) -> list[tuple[datetime, str]]:
    # The moments customers come on `day`, and to which side, the earliest first. `that_morning` gives the shop's zone.
    # No two in one minute: with one seller on a side, two sales a second apart would look typed by a machine.
    more = MORE_ON_SATURDAY if day.weekday() == SATURDAY else 0
    sides = [side for side, (fewest, most) in SALES_A_DAY.items() for _ in range(draws.randint(fewest, most) + more)]
    minutes = draws.sample(range(MINUTES_OPEN), len(sides))
    opens = datetime.combine(day, FIRST_CUSTOMER, tzinfo=that_morning.tzinfo)
    # Some seconds past the minute, as a sale is; a tap is on the minute, so the two never share a moment.
    return sorted(
        (opens + timedelta(minutes=minute, seconds=draws.randint(1, 59)), side)
        for minute, side in zip(minutes, sides, strict=True)
    )


def _basket(side: str, draws: random.Random) -> tuple[SoldLine, ...]:
    # What one customer asks for: one to three different products.
    lines: list[SoldLine] = []
    for _ in range(draws.choice(PRODUCTS_A_SALE)):
        taken = {line.product for line in lines}
        on_offer = [wanted for wanted in WANTED[side] if wanted.product not in taken]
        (wanted,) = draws.choices(on_offer, weights=[wanted.how_often for wanted in on_offer])
        item, unit = _sold_as(wanted.product, wanted.unit)
        if unit.is_weighed:
            # By the half kilo, as the scale reads: 2.5 kg. Exact, a Decimal, never a float (rule 3).
            quantity = Decimal(draws.randint(2 * wanted.fewest, 2 * wanted.most)) / 2
        else:
            quantity = Decimal(draws.randint(wanted.fewest, wanted.most))
        assert unit.retail is not None  # WANTED names only priced ones (test_past_sales_sell_only_what_is_for_sale)
        lines.append(SoldLine(item.name, unit.name, quantity, Decimal(unit.retail)))
    return tuple(lines)


def _spares(side: str, line: SoldLine, shelf: dict[tuple[str, str], Decimal]) -> bool:
    # Whether the shelf can give this and still hold one of the product's first kipimo: so on the morning the demo is
    # made no shelf is empty, whatever the draws, and none was ever below 0.
    item, unit = _sold_as(line.product, line.unit)
    return shelf[side, item.name] - line.quantity * Decimal(unit.factor) >= Decimal(item.units[0].factor)


def _who_sells(at_work: list[Shift], side: str, moment: datetime) -> str | None:
    # The side's own seller if they are in; else whoever works on every side, as Meneja does; else nobody.
    for on_side in (side, None):
        for shift in at_work:
            if shift.side == on_side and shift.covers(moment):
                return shift.person
    return None


def _sold_as(product: str, unit: str) -> tuple[DemoProduct, DemoUnit]:
    item = _BY_NAME[product]
    return item, next(sold for sold in item.units if sold.name == unit)


def _size(product: str, unit: str) -> Decimal:
    return Decimal(_sold_as(product, unit)[1].factor)


_BY_NAME = {item.name: item for item in DEMO_PRODUCTS}
