"""apps/demo/past_openings.py — the mornings the demo's drawers were opened, on the days before today (CASH-1): each
one's moment, side, opener and the money counted, worked out from the taps alone. It saves nothing: the seed sends these
to the server as a laptop sends its openings (apps/demo/sending.py), before the day's sales (apps/demo/past_sales.py).

    who came       Meneja 07:14 · Asha 07:21 · Baraka 09:10
    07:17 Dawa     Meneja, who may count every side's drawer, came before Asha   → 23,500
    07:21 Vyakula  Meneja again, one drawer after the other                      → 18,000
    08:20 Vyakula  the day's first sale: its cash joins a day that is open

So the demo's days look as a shop's do now that *Uza* waits for the drawer: every past sale has a drawer that somebody
opened before it (test_past_openings.py proves it, over three years of dates). Today's is left closed: the visitor opens
it, on *Droo* or as *Uza* asks.

A day's amounts are drawn from that day's own fixed seed, as its sales are, so every reset opens it with the same money,
and a day keeps it from one morning to the next. A seed of their own: drawn from the sales' one, they would change every
sale a visitor has already seen. Who opened it may change, as who sold may: the days somebody is late or absent are
counted back from yesterday (DemoPerson.odd_days).

Made up, as everything on the demo is (rule 10).
"""

import random
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from apps.demo.past_sales import SALES_A_DAY, Shift

# The fixed seed each day's draws start from, with the day's own date; another than the sales' (SALES_SEED). Any number
# does; changing it changes every opening.
OPENINGS_SEED = 10

# What a drawer starts the day with: change for the first customers, left from the evening before, in notes and coins of
# 500 and up.
LEAST_CHANGE = 10_000
MOST_CHANGE = 40_000
COIN = 500

# How many minutes after coming in, or after the other side's drawer, the money is counted: soon, so the drawer is open
# before the first customer (FIRST_CUSTOMER) even on Meneja's two, the second at most 12 minutes after he comes.
COUNTED_WITHIN = (2, 5)


@dataclass(frozen=True)
class PastOpening:
    at: datetime
    side: str
    opener: str
    cash: Decimal


def past_openings(shifts: Iterable[Shift]) -> list[PastOpening]:
    """Every drawer opened on the days in `shifts`, one a side each day, the earliest first. The same shifts always give
    the same openings."""
    in_that_day: dict[date, list[Shift]] = defaultdict(list)
    for shift in shifts:
        in_that_day[shift.came.date()].append(shift)
    openings: list[PastOpening] = []
    for day, at_work in in_that_day.items():
        draws = random.Random(f"{OPENINGS_SEED} {day.isoformat()}")
        # When each person is done with the drawer they opened before, if they did: nobody counts two at once.
        done: dict[str, datetime] = {}
        for side in SALES_A_DAY:
            # Drawn before asking who came, so a side nobody opened never moves the next one's draws.
            cash = Decimal(draws.randrange(LEAST_CHANGE, MOST_CHANGE + COIN, COIN))
            counting = timedelta(minutes=draws.randint(*COUNTED_WITHIN), seconds=draws.randint(1, 59))
            # Whoever may count this side's drawer: its own seller, and whoever works on every side, as a manager does.
            may_count = [shift for shift in at_work if shift.side in (side, None)]
            if not may_count:
                continue
            first = min(may_count, key=lambda shift: shift.came)
            at = max(first.came, done.get(first.person, first.came)) + counting
            done[first.person] = at
            openings.append(PastOpening(at, side, first.person, cash))
    return sorted(openings, key=lambda opening: opening.at)
