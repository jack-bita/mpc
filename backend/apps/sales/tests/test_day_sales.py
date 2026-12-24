"""apps/sales/tests/test_day_sales.py — one day's sales, as *Mauzo* lists them (SALE-17).

    GET /api/v1/sales/sales/?day=2026-12-23      the day's sales, newest first, 50 at a time

    12:03  Staff A · Dawa       3 × kilo of pumba, 1 × bag      69,200
    11:40  Staff A · Vyakula    a bag of pumba                  40,000

Behind `report.view`, as the totals are (test_sale_totals.py), whose sum the list must always add up to. The shop is
conftest.py's. Fake data only: the repo is public (03 §10).
"""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.core.api.pagination import CursorPage
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import Device, StaffMember
from apps.sales.api.views import SaleViewSet
from apps.sales.models import Sale, SaleStatus
from apps.sales.tests.helpers import client_for, in_arusha, pumba_units, sold
from apps.shops.models import Side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]
Sell = Callable[..., Sale]

SALES = "/api/v1/sales/sales/"
WEDNESDAY = {"day": "2026-12-23"}


def listed(staff: StaffMember, day: str = "2026-12-23") -> Any:
    response = client_for(staff).get(SALES, {"day": day})
    assert response.status_code == 200, response.json()
    return response.json()["results"]


def ids(*sales: Sale) -> list[str]:
    return [str(sale.pk) for sale in sales]


# --- The list


def test_a_sale_in_the_list_says_when_who_where_what_and_how_much(
    dawa: Side, device_a: Device, staff_a: StaffMember, baba: StaffMember
) -> None:
    # Written out whole, so nothing else is in the answer: no buying price, which is behind `cost.view` (02 §5). The
    # products in the order the seller put them in, each with its unit's two words, as Swahili changes the word with the
    # count ("mfuko 1", "mifuko 2") and the page picks it.
    bag, kilo = pumba_units(dawa)
    sale = sold(
        dawa, device_a, staff_a, (kilo, "3", "1400"), (bag, "1", "65000"), number="D1-0014", at=in_arusha(23, 12, 3)
    )

    assert listed(baba) == [
        {
            "id": str(sale.pk),
            "number": "D1-0014",
            "made_at": "2026-12-23T09:03:00Z",
            "by": staff_a.display_name,
            "side": dawa.name,
            "total": "69200.00",
            "lines": [
                {"product": "Pumba ya mahindi", "quantity": "3.000", "word_one": "kilo", "word_many": "kilo"},
                {"product": "Pumba ya mahindi", "quantity": "1.000", "word_one": "mfuko", "word_many": "mifuko"},
            ],
        }
    ]


def test_a_days_sales_come_newest_made_first_whenever_they_were_sent(
    sell: Sell, dawa: Side, vyakula: Side, baba: StaffMember
) -> None:
    # By when each was made in the shop, not when it reached the server: the 09:20 was sent last, after a morning with
    # no internet, and still stands first of the day, so last in the list.
    at_noon = sell(dawa, "3000", in_arusha(23, 12, 3))
    before_noon = sell(vyakula, "2000", in_arusha(23, 11, 40))
    early = sell(vyakula, "1000", in_arusha(23, 9, 20), received_at=in_arusha(23, 15))

    assert [row["id"] for row in listed(baba)] == ids(at_noon, before_noon, early)


def test_the_list_holds_its_own_day_alone_by_the_shops_clock(sell: Sell, dawa: Side, baba: StaffMember) -> None:
    # 00:30 on the 23rd in Arusha is still the 22nd in UTC (02 §1). Sold on the 22nd and sent on the 23rd: the 22nd's.
    sell(dawa, "1000", in_arusha(22, 16), received_at=in_arusha(23, 8))
    after_midnight = sell(dawa, "2000", in_arusha(23, 0, 30))
    sell(dawa, "3000", in_arusha(24, 0, 30))

    assert [row["id"] for row in listed(baba)] == ids(after_midnight)


def test_the_list_adds_up_to_the_days_total(sell: Sell, dawa: Side, vyakula: Side, baba: StaffMember) -> None:
    # The sales of every state a sale can be in: the list shows the ones the total counts, or Baba adds up a day that
    # doesn't come to its own total. (SALE-11 will show a cancelled one too, crossed out.)
    for number, status in enumerate(SaleStatus.values):
        for side in (dawa, vyakula):
            sale = sell(side, str(1000 * (number + 1)), in_arusha(23, 9 + number))
            with shop_context(sale.shop_id):
                Sale.objects.filter(pk=sale.pk).update(status=status)

    rows = listed(baba)
    day = client_for(baba).get("/api/v1/sales/totals/", {"first": "2026-12-23", "last": "2026-12-23"}).json()

    assert len(rows) == day["count"] == 2
    assert sum(Decimal(row["total"]) for row in rows) == Decimal(day["total"])


def test_a_long_day_comes_in_pages_and_a_sale_arriving_between_repeats_none(
    sell: Sell, dawa: Side, baba: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Two to a page here, fifty in the shop. A new sale at the top would push the others down a place: a cursor keeps
    # its own, so *Onyesha zaidi* never shows a sale twice, nor passes one over.
    monkeypatch.setattr(CursorPage, "page_size", 2)
    first, second, third = (sell(dawa, "1000", in_arusha(23, hour)) for hour in (9, 10, 11))
    client = client_for(baba)

    page = client.get(SALES, WEDNESDAY).json()
    sell(dawa, "1000", in_arusha(23, 12))
    rest = client.get(page["next"]).json()

    assert [row["id"] for row in page["results"]] == ids(third, second)
    assert [row["id"] for row in rest["results"]] == ids(first)
    assert rest["next"] is None


# --- Who sees what


def test_a_manager_of_one_side_lists_that_side_alone(
    sell: Sell, dawa: Side, vyakula: Side, staff_a: StaffMember, give_role: GiveRole
) -> None:
    # Dawa's manager also sells on Vyakula: the list follows `report.view` alone, not every side they work on.
    give_role(staff_a, RoleTemplate.MANAGER, dawa)
    give_role(staff_a, RoleTemplate.SELLER, vyakula)
    ours = sell(dawa, "1000", in_arusha(23, 9))
    sell(vyakula, "2000", in_arusha(23, 10))

    assert [row["id"] for row in listed(staff_a)] == ids(ours)


def test_a_seller_is_refused_the_list(sell: Sell, dawa: Side, staff_a: StaffMember, give_role: GiveRole) -> None:
    # Even one with only her own sales in it: what the side took is for the reports' readers (01 §6).
    give_role(staff_a, RoleTemplate.SELLER, dawa)
    sell(dawa, "1000", in_arusha(23))

    assert client_for(staff_a).get(SALES, WEDNESDAY).status_code == 403


def test_another_shops_sales_are_never_listed(sell: Sell, dawa: Side, staff_client_b: APIClient) -> None:
    sell(dawa, "1000", in_arusha(23))

    assert staff_client_b.get(SALES, WEDNESDAY).json()["results"] == []


def test_the_sale_routes_name_their_permissions() -> None:
    # The shared staff clients hold every key, so they can't catch a route behind the wrong one (.claude/rules).
    assert SaleViewSet.action_permissions == {"list": Permission.REPORT_VIEW, "retrieve": Permission.REPORT_VIEW}


# --- What is asked, and what it costs


@pytest.mark.parametrize(("query", "code"), [({}, "required"), ({"day": "2026-13-01"}, "invalid")])
def test_a_day_that_cant_be_read_is_refused(query: dict[str, str], code: str, baba: StaffMember) -> None:
    response = client_for(baba).get(SALES, query)

    assert (response.status_code, response.json()["fields"]) == (400, {"day": [code]})


def test_a_page_costs_the_same_queries_for_any_number_of_sales(
    sell: Sell, dawa: Side, vyakula: Side, baba: StaffMember
) -> None:
    # The sides, the sellers, the products and their units come with the sales, never one question per sale.
    def queries() -> int:
        with CaptureQueriesContext(connection) as captured:
            listed(baba)
        return len(captured)

    sell(dawa, "1000", in_arusha(23, 8))
    few = queries()
    for minute in range(10):
        sell(dawa, "1000", in_arusha(23, 9, minute))
        sell(vyakula, "1000", in_arusha(23, 10, minute))

    assert queries() == few
