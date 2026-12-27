"""apps/inventory/tests/test_expiring_route.py — the lots that expire soon, the nearest date on top (STK-11, 02 §15).

    GET /api/v1/inventory/stock/expiring/

    today is 27 Dec 2026        ends          days left    on the list (90 days)
    Albendazole  ALB-002        20 Dec 2026   −7           yes, on top: expired, and still on the shelf
    Ivermectin   IVM-014        21 Jan 2027   25           yes
    the kideri vaccine KDR-118  17 Mar 2027   80           yes
    Ivermectin   IVM-021        31 Jan 2028   400          no

How near is "soon" is each side's own rule, `expiry.alert_days`, 90 unless the owner changes it. Whoever works on a side
sees that side's lots, as on *Mzigo*. The days are counted from the shop's today, whatever day the tests run. Who asks
is in conftest.py, and the goods in shelves.py. Fake data only: the repo is public (03 §10).
"""

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.catalog.services import archive_product
from apps.core.settings_registry import EXPIRY_ALERT_DAYS
from apps.core.tenancy import shop_context
from apps.inventory.models import StockBalance
from apps.inventory.selectors import MOST_EXPIRING, expiring_lots
from apps.inventory.tests.shelves import client_for, moves, product, sold
from apps.people.models import StaffMember
from apps.people.services import suspend
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import set_setting

pytestmark = pytest.mark.django_db

EXPIRING = "/api/v1/inventory/stock/expiring/"


def asked(staff: StaffMember) -> Any:
    response = client_for(staff).get(EXPIRING)
    assert response.status_code == 200, response.json()
    return response.json()


def lots(answer: Any) -> list[tuple[str, int]]:
    # Each line's lot with its days left, top to bottom.
    return [(row["lot_number"], row["days_left"]) for row in answer["rows"]]


@pytest.fixture
def today(shop_a: Shop) -> dt.date:
    return shop_today(shop_a)


def ends_in(days: int, today: dt.date) -> dt.date:
    return today + dt.timedelta(days=days)


def alert_days(shop: Shop, side: Side, days: int, *, starts: dt.date | None = None) -> None:
    # The owner changes a side's rule in *Mipangilio ya duka*, from today unless told otherwise.
    with shop_context(shop):
        set_setting(
            shop,
            key=EXPIRY_ALERT_DAYS.key,
            value=str(days),
            effective_from=starts or shop_today(shop),
            side=side,
            by=None,
        )


# --- What a line says


def test_a_line_says_the_lot_its_side_and_the_days_left(
    shop_a: Shop, side_a: Side, asha: StaffMember, today: dt.date
) -> None:
    # Written out whole, so nothing else is in the answer: not what the lot cost, which is behind `cost.view` (02 §5).
    # The quantity in the base unit, with the vipimo beside it, as on Mzigo: the app writes "chupa 8" (stockText).
    item = product("Ivermectin 1% 50 ml", side_a, unit="L", sold_as=[("0.05", "chupa", "chupa")], lots=True)
    moves(item, side_a, "0.4", lot="IVM-014", ends=ends_in(25, today))
    moves(item, side_a, "1", lot="IVM-021", ends=ends_in(400, today))

    answer = asked(asha)

    # The line's own id, the total's: one lot can stand on two sides, as two lines.
    assert uuid.UUID(answer["rows"][0].pop("id"))
    assert answer == {
        "today": today.isoformat(),
        "count": 1,
        "rows": [
            {
                "product": str(item.pk),
                "name": "Ivermectin 1% 50 ml",
                "side": side_a.name,
                "lot_number": "IVM-014",
                "expiry_date": ends_in(25, today).isoformat(),
                "days_left": 25,
                "quantity": "0.400",
                "base_unit": "L",
                "units": [
                    {
                        "factor": "0.050",
                        "word_one": "chupa",
                        "word_many": "chupa",
                        "is_weighed": False,
                        "is_default": True,
                    }
                ],
            }
        ],
    }


def test_the_nearest_date_stands_on_top_an_expired_lot_first(side_a: Side, asha: StaffMember, today: dt.date) -> None:
    # In no order of name or of arrival. The expired one stays until nothing is left of it (Jack, STK-11): it is the
    # one somebody must take off the shelf.
    vaccine = product("Chanjo ya kideri", side_a, unit="pcs", lots=True)
    ivermectin = product("Ivermectin", side_a, unit="L", lots=True)
    albendazole = product("Albendazole", side_a, unit="L", lots=True)
    moves(vaccine, side_a, "20", lot="KDR-118", ends=ends_in(80, today))
    moves(albendazole, side_a, "3", lot="ALB-002", ends=ends_in(-7, today))
    moves(ivermectin, side_a, "8", lot="IVM-014", ends=ends_in(25, today))

    assert lots(asked(asha)) == [("ALB-002", -7), ("IVM-014", 25), ("KDR-118", 80)]


def test_lots_of_one_day_stand_by_name_then_by_number(side_a: Side, asha: StaffMember, today: dt.date) -> None:
    # The same order each time it is asked, or the lines would jump about on a page that asks again every minute.
    day = ends_in(10, today)
    second, first = (product(name, side_a, unit="L", lots=True) for name in ("ivermectin", "Albendazole"))
    moves(second, side_a, "1", lot="B", ends=day)
    moves(second, side_a, "1", lot="A", ends=day)
    moves(first, side_a, "1", lot="C", ends=day)

    assert [row["name"] + " " + row["lot_number"] for row in asked(asha)["rows"]] == [
        "Albendazole C",
        "ivermectin A",
        "ivermectin B",
    ]


# --- How near is "soon"


def test_soon_is_90_days_that_day_counted(side_a: Side, asha: StaffMember, today: dt.date) -> None:
    # 02 §15, item 12: the alert when days left ≤ `expiry.alert_days`. A lot is good on the day printed on its box, so
    # one that ends today has 0 days left, and has not expired.
    item = product("Ivermectin", side_a, unit="L", lots=True)
    for days in (-1, 0, 90, 91):
        moves(item, side_a, "1", lot=f"LOT{days}", ends=ends_in(days, today))

    assert lots(asked(asha)) == [("LOT-1", -1), ("LOT0", 0), ("LOT90", 90)]


def test_each_side_has_its_own_days(shop_a: Shop, side_a: Side, foods: Side, baba: StaffMember, today: dt.date) -> None:
    # The owner gives Dawa 30 days: Dawa's list gets shorter, and Vyakula's stays at 90. The same salt on both.
    salt = product("Chumvi", side_a, foods, lots=True)
    for side in (side_a, foods):
        moves(salt, side, "5", lot="S-1", ends=ends_in(60, today))
        moves(salt, side, "5", lot="S-2", ends=ends_in(30, today))
    alert_days(shop_a, side_a, 30)

    seen = [(row["lot_number"], row["side"]) for row in asked(baba)["rows"]]
    assert sorted(seen) == sorted([("S-1", foods.name), ("S-2", side_a.name), ("S-2", foods.name)])

    # And longer: a date further off than 90 comes on.
    alert_days(shop_a, foods, 365)
    moves(salt, foods, "5", lot="S-3", ends=ends_in(300, today))
    moves(salt, side_a, "5", lot="S-3", ends=ends_in(300, today))
    assert [row["side"] for row in asked(baba)["rows"] if row["lot_number"] == "S-3"] == [foods.name]


def test_days_that_start_later_wait_for_their_day(
    shop_a: Shop, side_a: Side, asha: StaffMember, today: dt.date
) -> None:
    # The owner gives Dawa 30 days, starting in 5 days: until then its list goes by the 90 it has now.
    item = product("Ivermectin", side_a, unit="L", lots=True)
    moves(item, side_a, "8", lot="IVM-014", ends=ends_in(60, today))
    starts = today + dt.timedelta(days=5)
    alert_days(shop_a, side_a, 30, starts=starts)

    assert lots(asked(asha)) == [("IVM-014", 60)]

    # On the day itself, 55 days are left, more than 30, so it goes.
    with shop_context(shop_a):
        assert expiring_lots(shop_a, sides=[side_a.pk], today=starts - dt.timedelta(days=1)).count == 1
        assert expiring_lots(shop_a, sides=[side_a.pk], today=starts).count == 0


def test_the_days_are_counted_from_the_shops_today(
    side_a: Side, asha: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # At 22:30 UTC on 27 December it is 01:30 on the 28th in Arusha: a lot good until the 27th has expired there,
    # though the server's own day is still the 27th.
    item = product("Albendazole", side_a, unit="L", lots=True)
    moves(item, side_a, "3", lot="ALB-002", ends=dt.date(2026, 12, 27))
    monkeypatch.setattr(timezone, "now", lambda: dt.datetime(2026, 12, 27, 22, 30, tzinfo=dt.UTC))

    answer = asked(asha)

    assert answer["today"] == "2026-12-28"
    assert lots(answer) == [("ALB-002", -1)]


# --- Which lots


def test_a_lot_sold_out_or_below_zero_is_not_on_it(side_a: Side, asha: StaffMember, today: dt.date) -> None:
    # Nobody can take a bottle off the shelf that is not there. Nor one the book owes (D10).
    item = product("Ivermectin", side_a, unit="L", lots=True)
    soon = ends_in(5, today)
    moves(item, side_a, "8", lot="GONE", ends=soon)
    sold(item, side_a, "8", lot="GONE", ends=soon)
    sold(item, side_a, "2", lot="OWED", ends=soon)
    moves(item, side_a, "8", lot="HERE", ends=soon)
    sold(item, side_a, "7.5", lot="HERE", ends=soon)

    answer = asked(asha)

    assert [(row["lot_number"], row["quantity"]) for row in answer["rows"]] == [("HERE", "0.500")]
    assert answer["count"] == 1


def test_a_lot_with_no_date_is_not_on_it(side_a: Side, asha: StaffMember) -> None:
    # Nobody could read its date: nothing says when it ends. The product's own page says so, and STK-3 flags it.
    moves(product("Albendazole", side_a, unit="L", lots=True), side_a, "3", lot="ALB-1", ends=None)

    assert asked(asha)["rows"] == []


def test_a_stopped_products_lot_stays_while_some_is_left(
    shop_a: Shop, side_a: Side, asha: StaffMember, today: dt.date
) -> None:
    # The shop sells it no more, and its bottles expire on the shelf all the same.
    item = product("Dawa ya zamani", side_a, unit="L", lots=True)
    moves(item, side_a, "4", lot="OLD-1", ends=ends_in(3, today))
    with shop_context(shop_a):
        archive_product(item, version=item.version, reason="Haiji tena", by=None)

    assert lots(asked(asha)) == [("OLD-1", 3)]


def test_past_the_most_it_shows_the_nearest_and_counts_them_all(
    side_a: Side, asha: StaffMember, today: dt.date
) -> None:
    # A side whose owner set ten years would otherwise answer its whole shelf at once.
    item = product("Ivermectin", side_a, unit="L", lots=True)
    for n in reversed(range(MOST_EXPIRING + 2)):
        moves(item, side_a, "1", lot=f"L{n:03}", ends=ends_in(n // 2, today))

    answer = asked(asha)

    assert answer["count"] == MOST_EXPIRING + 2
    assert [row["lot_number"] for row in answer["rows"]] == [f"L{n:03}" for n in range(MOST_EXPIRING)]


# --- Who sees it


def test_a_seller_sees_their_own_sides_lots_and_baba_both(
    side_a: Side, foods: Side, asha: StaffMember, baraka: StaffMember, baba: StaffMember, today: dt.date
) -> None:
    # One lot of a salt sold on both sides is two lines for Baba, and one for Asha: what Vyakula holds of it is not
    # told to her, in the lines or in their number.
    salt = product("Chumvi", side_a, foods, lots=True)
    moves(salt, side_a, "36", lot="S-1", ends=ends_in(9, today))
    moves(salt, foods, "41", lot="S-1", ends=ends_in(9, today))

    def seen(staff: StaffMember) -> Any:
        answer = asked(staff)
        assert answer["count"] == len(answer["rows"])
        return sorted((row["side"], row["quantity"]) for row in answer["rows"])

    assert seen(asha) == [(side_a.name, "36.000")]
    assert seen(baraka) == [(foods.name, "41.000")]
    assert seen(baba) == sorted([(side_a.name, "36.000"), (foods.name, "41.000")])


def test_another_shop_and_a_suspended_seller_get_nothing(
    shop_a: Shop, side_a: Side, side_b: Side, asha: StaffMember, baba: StaffMember, today: dt.date
) -> None:
    moves(product("Dawa ya jirani", side_b, unit="L", lots=True), side_b, "9", lot="J-1", ends=ends_in(2, today))
    assert (asked(baba)["count"], asked(baba)["rows"]) == (0, [])

    moves(product("Ivermectin", side_a, unit="L", lots=True), side_a, "8", lot="IVM-014", ends=ends_in(25, today))
    assert lots(asked(asha)) == [("IVM-014", 25)]
    with shop_context(shop_a):
        suspend(asha, reason="Likizo", by=baba)
    asha.refresh_from_db()
    # Suspended, she sees no side, her own included.
    assert (asked(asha)["count"], asked(asha)["rows"]) == (0, [])


def test_the_lines_and_their_number_come_from_one_question(side_a: Side, asha: StaffMember, today: dt.date) -> None:
    # A sale posted between two questions could leave three lines under a count of four, and the page would say
    # "3 za kwanza kati ya 4". One question sees one moment.
    item = product("Ivermectin", side_a, unit="L", lots=True)
    moves(item, side_a, "8", lot="IVM-014", ends=ends_in(25, today))

    with CaptureQueriesContext(connection) as asked_of_the_database:
        assert asked(asha)["count"] == 1

    totals = [query["sql"] for query in asked_of_the_database if StockBalance._meta.db_table in query["sql"]]
    assert len(totals) == 1


# --- How much it costs


def test_the_list_costs_the_same_queries_for_ten_lots_or_a_hundred(
    side_a: Side, asha: StaffMember, today: dt.date
) -> None:
    def queries() -> int:
        with CaptureQueriesContext(connection) as asked_of_the_database:
            answer = asked(asha)
        assert len(answer["rows"]) == made
        return len(asked_of_the_database)

    made = 0
    counted: list[int] = []
    for upto in (10, 100):
        for number in range(made, upto):
            item = product(f"Dawa {number}", side_a, unit="L", sold_as=[("1", "chupa", "chupa")], lots=True)
            moves(item, side_a, "5", lot="A", ends=ends_in(number % 90, today))
        made = upto
        counted.append(queries())

    assert counted[0] == counted[1]
