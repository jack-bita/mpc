"""apps/demo/tests/test_past_openings.py — the mornings the demo's drawers were opened, before any is saved (CASH-1):
who opened which side's drawer, when, and with how much, worked out from the taps alone (apps/demo/past_openings.py), so
these need no database and can ask about years of mornings.

Each rule is worked out here again another way, from the taps themselves, as the past sales' are (test_past_sales.py,
whose mornings and whose reading of who was in these share): a drawer opened by someone still at home, or after the
day's first sale, would make two of the demo's pages disagree.
"""

from collections import defaultdict
from datetime import date, timedelta
from functools import cache

import pytest

from apps.demo import services
from apps.demo.past_openings import PastOpening
from apps.demo.tests.test_past_sales import ARUSHA, MONTH_ENDS, MORNINGS, at_the_shop, sold_by

# Whoever may count each side's drawer (drawer.count): its own seller, and the manager, on both.
MAY_COUNT = {"D": ("Asha", "Meneja"), "F": ("Baraka", "Meneja")}


@pytest.fixture(autouse=True)
def the_whole_span(from_last_month: None, with_past_sales: None) -> None:
    # The demo's own first day, and its own openings, which conftest.py takes away from the tests that build the shop.
    pass


@cache
def opened_by(today: date) -> list[PastOpening]:
    # The openings a demo made on the morning of `today` holds, worked out once a morning for all the tests here.
    return services._past_openings(today, ARUSHA)


def test_each_drawer_is_opened_once_on_every_working_day_and_never_today() -> None:
    # Both sides', Monday to Saturday from the 1st of last month to yesterday. Never today's: the visitor opens it.
    for today in MONTH_ENDS:
        first_day = services._history_starts(today)
        days = [first_day + timedelta(days=n) for n in range((today - first_day).days)]
        expected = [(day, side) for day in days if day.weekday() != 6 for side in ("D", "F")]
        assert sorted((opening.at.date(), opening.side) for opening in opened_by(today)) == expected, today


@pytest.mark.parametrize("mornings", [MONTH_ENDS, MORNINGS], ids=["month ends", "every morning"])
def test_whoever_came_first_opens_the_drawer(mornings: list[date]) -> None:
    # Of the two who may count that side's: so on the day Baraka came at 09:10, Meneja had opened Vyakula's.
    openers: dict[str, set[str]] = defaultdict(set)
    for today in mornings:
        shop = at_the_shop(today)
        for opening in opened_by(today):
            came = {
                name: shop[name, opening.at.date()][0]
                for name in MAY_COUNT[opening.side]
                if (name, opening.at.date()) in shop
            }
            assert came[opening.opener] == min(came.values()), (today, opening)
            # Once in, and not at once: a drawer is counted first.
            assert came[opening.opener] < opening.at < came[opening.opener] + timedelta(minutes=15), (today, opening)
            openers[opening.side].add(opening.opener)
    # Each of them does, on some morning: a rule nothing ever meets would prove nothing.
    assert openers == {side: set(names) for side, names in MAY_COUNT.items()}


@pytest.mark.parametrize("mornings", [MONTH_ENDS, MORNINGS], ids=["month ends", "every morning"])
def test_a_drawer_is_open_before_its_first_sale(mornings: list[date]) -> None:
    # As Uza asks for it (CASH-1): no sale of the demo's was made with the drawer closed.
    for today in mornings:
        opened = {(opening.at.date(), opening.side): opening.at for opening in opened_by(today)}
        for sale in sold_by(today):
            assert opened[sale.at.date(), sale.side] < sale.at, (today, sale)


def test_nobody_counts_two_drawers_at_once() -> None:
    # Meneja opens both on the mornings he is first: one, then the other, each on its own side's laptop.
    twice = 0
    for today in MONTH_ENDS:
        by_person = defaultdict(list)
        for opening in opened_by(today):
            by_person[opening.opener, opening.at.date()].append(opening.at)
        for moments in by_person.values():
            if len(moments) == 2:
                twice += 1
                assert max(moments) - min(moments) > timedelta(minutes=1), today
    assert twice > 0


def test_a_morning_starts_with_change_to_give() -> None:
    # Whole shillings, nothing below a coin of 500: some change for the first customer's 10,000, never a day's takings.
    for today in MONTH_ENDS:
        for opening in opened_by(today):
            assert 10_000 <= opening.cash <= 40_000, (today, opening)
            assert opening.cash % 500 == 0, (today, opening)
    # Not the same every morning, as no shop's is.
    assert len({opening.cash for opening in opened_by(MONTH_ENDS[0])}) > 5


def test_a_day_keeps_its_opening_from_one_morning_to_the_next() -> None:
    # As its sales do: a visitor who saw 23 December opened with 20,000 sees it on every later morning. Who opened it,
    # and so when, may change, as the odd days are counted back from yesterday.
    def amounts(today: date) -> dict[tuple[date, str], object]:
        return {(opening.at.date(), opening.side): opening.cash for opening in opened_by(today)}

    for today in [*MORNINGS, *(end + timedelta(days=1) for end in MONTH_ENDS)]:
        since = services._history_starts(today)
        now, before = amounts(today), amounts(today - timedelta(days=1))
        assert {key: cash for key, cash in before.items() if key[0] >= since}.items() <= now.items(), today
    # And the same morning always gives the same openings, worked out afresh.
    assert opened_by.__wrapped__(date(2026, 12, 24)) == opened_by(date(2026, 12, 24))
