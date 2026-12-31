"""apps/demo/tests/conftest.py — the demo's tests make the shop without its days before today, unless a test asks for
them (DATA-8, DATA-2).

The taps go through the push one by one, as a laptop's do, some 30 milliseconds each: the demo's days from the 1st of
last month hold some 300, which cost the seed some 15 seconds, and the demo's tests make the shop some 65 times, all
one after another, so every run would wait over a quarter of an hour more, for taps most of them never read. So the
seed runs here with no days before today (its first day is today): its rules, its people and their rates start today,
as before DATA-8, and the two laptops are paired but send nothing. A test about the newest days, the taps, their
flags, the meal money and the advances counted back from yesterday, or the change log they fill, takes `three_weeks`:
DATA-8's span, 21 days back, which holds every one of them. Only a test about the whole span, the month gone by, its pay
and its own days, or the shop as the demo makes it, takes `from_last_month`, and gets the seed as the demo runs it. The
browser tests (make check-e2e) always run it whole.

And without its past sales (DATA-9), for the same reason: up to some 500 more pushes on the whole span, each with more
rows than a tap. Nor the mornings its drawers were opened (CASH-1), some 100 more, which only a day's sales give a
meaning. The demo's two laptops are paired all the same. A test about either takes `with_past_sales`, beside the span it
needs, and gets both; the rules they keep are proven with no database (test_past_sales.py, test_past_openings.py).
"""

from datetime import date, timedelta

import pytest

from apps.demo import services

# The demo's own first day, read once as the module is loaded, before any test replaces it.
HISTORY_STARTS = services._history_starts
# And what the seed sends as its sales, and as its drawers' openings, read the same way.
PAST_SALES = services._past_sales
PAST_OPENINGS = services._past_openings

# DATA-8's span, which holds every newest day: the odd days, the forgotten meal money and the advances counted back
# from yesterday reach 13 working days back, and 21 days hold 18.
THREE_WEEKS = timedelta(days=21)


@pytest.fixture(autouse=True)
def no_days_before_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services, "_history_starts", lambda today: today)


@pytest.fixture
def three_weeks(monkeypatch: pytest.MonkeyPatch, no_days_before_today: None) -> None:
    # After the autouse fixture, which it names so it runs first.
    def three_weeks_back(today: date) -> date:
        return today - THREE_WEEKS

    monkeypatch.setattr(services, "_history_starts", three_weeks_back)


@pytest.fixture
def from_last_month(monkeypatch: pytest.MonkeyPatch, no_days_before_today: None) -> None:
    # After the autouse fixture, which it names so it runs first: the demo's own first day again.
    monkeypatch.setattr(services, "_history_starts", HISTORY_STARTS)


@pytest.fixture(autouse=True)
def no_past_sales(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services, "_past_sales", lambda today, zone: [])
    monkeypatch.setattr(services, "_past_openings", lambda today, zone: [])


@pytest.fixture
def with_past_sales(monkeypatch: pytest.MonkeyPatch, no_past_sales: None) -> None:
    # After the autouse fixture, which it names so it runs first: the demo's own sales again, and the openings before
    # them.
    monkeypatch.setattr(services, "_past_sales", PAST_SALES)
    monkeypatch.setattr(services, "_past_openings", PAST_OPENINGS)
