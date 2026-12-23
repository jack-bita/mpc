"""apps/sales/tests/test_sale_totals.py — what the shop sold in a period, as *Mauzo* asks it (SALE-17).

    GET /api/v1/sales/totals/?first=2026-12-19&last=2026-12-23            a row per day that had sales
    GET /api/v1/sales/totals/?first=2026-01-01&last=2026-12-31&by=month   a row per month that had sales

The shop's days (made-up numbers), each sale a bag of pumba at a price of its own:

    Sat 19 Dec    Dawa 10,000    Vyakula 20,000
    Tue 22 Dec    Dawa  5,000
    Wed 23 Dec                   Vyakula 40,000

Behind `report.view`, on the sides where the person holds it: the rule itself, a side's rows shown behind a key of
their own, is the base's and has its own tests (backend/tests/test_route_permissions.py); these check that the totals
keep it, as a sum gives a hidden side away as surely as a row does. Fake data only: the repo is public (03 §10).
"""

import datetime as dt
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.catalog.models import SellingUnit
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import Device, StaffMember
from apps.people.services import suspend
from apps.sales.api.views import SaleTotalsViewSet
from apps.sales.models import Sale, SaleStatus
from apps.sales.tests.helpers import pumba_units, sold_bag
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]
Sell = Callable[..., Sale]

TOTALS = "/api/v1/sales/totals/"
THESE_DAYS = {"first": "2026-12-19", "last": "2026-12-23"}


def client_for(staff: StaffMember) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)  # type: ignore[arg-type]
    return client


def in_arusha(day: int, hour: int = 10, minute: int = 0, *, month: int = 12) -> dt.datetime:
    # A moment on the shop's clock, three hours ahead of UTC all year.
    return dt.datetime(2026, month, day, hour, minute, tzinfo=dt.timezone(dt.timedelta(hours=3)))


def live(side: Side) -> Side:
    # A side in use (ADR-0033): one is made switched off.
    with shop_context(side.shop_id):
        Side.objects.filter(pk=side.pk).update(is_live=True)
    side.refresh_from_db()
    return side


@pytest.fixture
def dawa(side_a: Side) -> Side:
    return live(side_a)


@pytest.fixture
def vyakula(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return live(add_side(shop=shop_a, code="F", name="Vyakula", by=None))


@pytest.fixture
def baba(staff_a2: StaffMember, give_role: GiveRole) -> StaffMember:
    give_role(staff_a2, RoleTemplate.OWNER, None)
    return staff_a2


@pytest.fixture
def sell(device_a: Device, staff_a: StaffMember) -> Sell:
    # Sells a bag on a side, each sale the laptop's next: `sell(dawa, "10000", in_arusha(19))`.
    bags: dict[Any, SellingUnit] = {}
    count = 0

    def sold(side: Side, price: str, at: dt.datetime, *, received_at: dt.datetime | None = None) -> Sale:
        nonlocal count
        count += 1
        if side.pk not in bags:
            bags[side.pk] = pumba_units(side, f"Pumba {side.name}")[0]
        return sold_bag(
            side,
            device_a,
            staff_a,
            number=f"{side.code}1-{count:04}",
            seq=count,
            bag=bags[side.pk],
            price=price,
            at=at,
            received_at=received_at,
        )

    return sold


@pytest.fixture
def the_shops_days(sell: Sell, dawa: Side, vyakula: Side) -> None:
    sell(dawa, "10000", in_arusha(19))
    sell(vyakula, "20000", in_arusha(19, 11))
    sell(dawa, "5000", in_arusha(22))
    sell(vyakula, "40000", in_arusha(23))


def totals(staff: StaffMember, **query: str) -> Any:
    response = client_for(staff).get(TOTALS, query or THESE_DAYS)
    assert response.status_code == 200, response.json()
    return response.json()


# --- The sums


@pytest.mark.usefixtures("the_shops_days")
def test_a_period_adds_up_each_side_and_has_a_row_per_day_newest_first(
    shop_a: Shop, dawa: Side, vyakula: Side, baba: StaffMember
) -> None:
    # Sunday the 20th and Monday the 21st sold nothing, so they have no row. Money comes as text, two places (rule 3).
    assert totals(baba) == {
        "first": "2026-12-19",
        "last": "2026-12-23",
        "today": shop_today(shop_a).isoformat(),
        "count": 4,
        "total": "75000.00",
        "sides": [
            {"id": str(dawa.pk), "name": dawa.name, "count": 2, "total": "15000.00"},
            {"id": str(vyakula.pk), "name": "Vyakula", "count": 2, "total": "60000.00"},
        ],
        "rows": [
            {"date": "2026-12-23", "count": 1, "total": "40000.00"},
            {"date": "2026-12-22", "count": 1, "total": "5000.00"},
            {"date": "2026-12-19", "count": 2, "total": "30000.00"},
        ],
    }


@pytest.mark.usefixtures("the_shops_days")
def test_a_year_has_a_row_per_month_newest_first(sell: Sell, dawa: Side, baba: StaffMember) -> None:
    # The last day of November and the first of December are two months, and a month's row carries its first day.
    sell(dawa, "7000", in_arusha(30, month=11))
    sell(dawa, "3000", in_arusha(1))

    year = totals(baba, first="2026-01-01", last="2026-12-31", by="month")

    assert year["rows"] == [
        {"date": "2026-12-01", "count": 5, "total": "78000.00"},
        {"date": "2026-11-01", "count": 1, "total": "7000.00"},
    ]
    assert (year["count"], year["total"]) == (6, "85000.00")


def test_a_period_counts_its_first_and_last_day_and_no_other(sell: Sell, dawa: Side, baba: StaffMember) -> None:
    for day in (18, 19, 23, 24):
        sell(dawa, "1000", in_arusha(day))

    assert [row["date"] for row in totals(baba)["rows"]] == ["2026-12-23", "2026-12-19"]


def test_a_sale_sent_late_counts_on_the_day_it_was_made(sell: Sell, dawa: Side, baba: StaffMember) -> None:
    # Sold on Tuesday with no internet, and sent on Wednesday: Tuesday's total grows, and Wednesday's doesn't.
    sell(dawa, "5000", in_arusha(22, 16), received_at=in_arusha(23, 8))

    assert totals(baba)["rows"] == [{"date": "2026-12-22", "count": 1, "total": "5000.00"}]


def test_a_day_is_the_shops_own_not_the_servers(sell: Sell, dawa: Side, baba: StaffMember) -> None:
    # Half past midnight on the 23rd in Arusha is still the 22nd in UTC, the server's clock (02 §1).
    sell(dawa, "5000", in_arusha(23, 0, 30))

    assert [row["date"] for row in totals(baba)["rows"]] == ["2026-12-23"]


def test_only_a_completed_sale_counts(sell: Sell, dawa: Side, baba: StaffMember) -> None:
    # Of every state a sale can be in, one brought the money in and handed the goods over. SALE-11 cancels a sale, and
    # the Foods side's wait for their cashier (R2): none of them is money the shop took.
    for number, status in enumerate(SaleStatus.values):
        sale = sell(dawa, str(1000 * (number + 1)), in_arusha(22))
        with shop_context(sale.shop_id):
            Sale.objects.filter(pk=sale.pk).update(status=status)
    completed = 1000 * (SaleStatus.values.index(SaleStatus.COMPLETED) + 1)

    day = totals(baba)

    assert (day["count"], day["total"]) == (1, f"{completed}.00")


def test_a_day_with_no_sales_is_zero_on_each_live_side(dawa: Side, vyakula: Side, baba: StaffMember) -> None:
    # Nothing sold is an answer too: 0 on each side in use, and no rows.
    empty = totals(baba)

    assert (empty["count"], empty["total"], empty["rows"]) == (0, "0.00", [])
    assert [(side["name"], side["count"], side["total"]) for side in empty["sides"]] == [
        (dawa.name, 0, "0.00"),
        ("Vyakula", 0, "0.00"),
    ]


def test_a_side_switched_off_shows_only_where_it_sold(sell: Sell, dawa: Side, vyakula: Side, baba: StaffMember) -> None:
    # A side not in use has no line of zeros. One that sold before it was switched off keeps its line in that period, or
    # the sides would no longer add up to the total.
    sell(vyakula, "40000", in_arusha(23))
    with shop_context(vyakula.shop_id):
        Side.objects.filter(pk=vyakula.pk).update(is_live=False)

    assert [side["name"] for side in totals(baba)["sides"]] == [dawa.name, "Vyakula"]
    assert [side["name"] for side in totals(baba, first="2026-12-01", last="2026-12-02")["sides"]] == [dawa.name]


# --- Who sees what


@pytest.mark.usefixtures("the_shops_days")
def test_a_manager_of_one_side_sees_that_side_alone(dawa: Side, staff_a: StaffMember, give_role: GiveRole) -> None:
    # Dawa's manager gets Dawa's total and Dawa's days: the 23rd, when only Vyakula sold, has no row, and nothing says
    # that Vyakula sold at all.
    give_role(staff_a, RoleTemplate.MANAGER, dawa)

    seen = totals(staff_a)

    assert (seen["count"], seen["total"]) == (2, "15000.00")
    assert [side["name"] for side in seen["sides"]] == [dawa.name]
    assert [(row["date"], row["total"]) for row in seen["rows"]] == [
        ("2026-12-22", "5000.00"),
        ("2026-12-19", "10000.00"),
    ]


@pytest.mark.usefixtures("the_shops_days")
def test_a_manager_of_one_side_who_sells_on_the_other_sees_the_one(
    dawa: Side, vyakula: Side, staff_a: StaffMember, give_role: GiveRole
) -> None:
    # Working on a side isn't enough: the totals follow `report.view` alone, never every side the person sees.
    give_role(staff_a, RoleTemplate.MANAGER, dawa)
    give_role(staff_a, RoleTemplate.SELLER, vyakula)

    seen = totals(staff_a)

    assert [side["name"] for side in seen["sides"]] == [dawa.name]
    assert (seen["count"], seen["total"]) == (2, "15000.00")


@pytest.mark.usefixtures("the_shops_days")
def test_a_seller_and_a_suspended_owner_are_refused(
    dawa: Side, staff_a: StaffMember, baba: StaffMember, give_role: GiveRole
) -> None:
    # Asha sells on Dawa, and what the whole side took is not hers to read (01 §6). A person suspended holds nothing.
    give_role(staff_a, RoleTemplate.SELLER, dawa)
    with shop_context(baba.shop_id):
        suspend(baba, reason="Mfano", by=None)
    baba.refresh_from_db()

    for person in (staff_a, baba):
        assert client_for(person).get(TOTALS, THESE_DAYS).status_code == 403


@pytest.mark.usefixtures("the_shops_days")
def test_another_shops_sales_never_count(side_b: Side, staff_client_b: APIClient) -> None:
    # Shop B's owner asks for the same days: none of shop A's sales, nor its sides.
    live(side_b)

    seen = staff_client_b.get(TOTALS, THESE_DAYS).json()

    assert (seen["count"], seen["total"], seen["rows"]) == (0, "0.00", [])
    assert [side["id"] for side in seen["sides"]] == [str(side_b.pk)]


def test_the_totals_route_names_its_permission() -> None:
    # The test clients hold every key, so they can't catch a route behind the wrong one (.claude/rules/backend.md).
    assert SaleTotalsViewSet.action_permissions == {"list": Permission.REPORT_VIEW}


# --- The period asked


@pytest.mark.parametrize(
    ("query", "field", "code"),
    [
        ({}, "first", "required"),
        ({"first": "2026-12-19"}, "last", "required"),
        ({"first": "2026-13-01", "last": "2026-12-23"}, "first", "invalid"),
        ({"first": "1999-12-31", "last": "2000-01-02"}, "first", "invalid"),
        ({**THESE_DAYS, "by": "week"}, "by", "invalid_choice"),
        ({"first": "2026-12-23", "last": "2026-12-22"}, "last", "sale.days_backwards"),
        # A year at most, a leap year's 366 days too: 1 January 2025 to 1 January 2026 is 366, a day more is refused.
        ({"first": "2025-01-01", "last": "2026-01-02"}, "last", "sale.too_many_days"),
    ],
)
def test_a_period_that_cant_be_read_is_refused_beside_its_box(
    query: dict[str, str], field: str, code: str, baba: StaffMember
) -> None:
    response = client_for(baba).get(TOTALS, query)

    assert response.status_code == 400
    assert response.json()["fields"][field] == [code]


def test_a_whole_leap_year_may_be_asked(baba: StaffMember) -> None:
    assert totals(baba, first="2028-01-01", last="2028-12-31", by="month")["count"] == 0


# --- What it costs


def test_a_year_costs_the_same_queries_for_any_number_of_sales(
    sell: Sell, dawa: Side, vyakula: Side, baba: StaffMember
) -> None:
    # The database adds the sales up; the server never reads them one by one, nor asks once per day or side.
    def queries() -> int:
        with CaptureQueriesContext(connection) as captured:
            totals(baba, first="2026-01-01", last="2026-12-31")
        return len(captured)

    sell(dawa, "1000", in_arusha(1))
    few = queries()
    for day in range(2, 14):
        sell(dawa, "1000", in_arusha(day))
        sell(vyakula, "1000", in_arusha(day))

    assert queries() == few
