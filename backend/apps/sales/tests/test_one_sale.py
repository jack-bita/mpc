"""apps/sales/tests/test_one_sale.py — one sale, whole, as its page on *Mauzo* shows it (SALE-17).

    GET /api/v1/sales/sales/{id}/

    D1-0014 · 23 Dec, 12:03 · Dawa · Staff A
      Kilo          0.5 × 1,400       700
      Mfuko 50 kg   2   × 61,000  122,000
      total                       122,700     cash 122,700

Behind `report.view`, as the day's list it is opened from (test_day_sales.py). A sale the person may not see is "not
found", exactly as one that never was, so the answer never tells that it exists (03 §5.4). The shop is conftest.py's.
Fake data only: the repo is public (03 §10).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import SellingUnit
from apps.catalog.services import archive_product, set_price
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import Device, StaffMember
from apps.sales.models import Sale
from apps.sales.tests.helpers import client_for, in_arusha, pumba_units, sold
from apps.shops.models import Side
from apps.shops.selectors import shop_today

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]
Sell = Callable[..., Sale]


def page_of(sale_id: object) -> str:
    return f"/api/v1/sales/sales/{sale_id}/"


@pytest.fixture
def units(dawa: Side) -> tuple[SellingUnit, SellingUnit]:
    # Pumba on Dawa, by the bag (listed at 65,000) and by the kilo (1,400).
    return pumba_units(dawa)


@pytest.fixture
def the_sale(units: tuple[SellingUnit, SellingUnit], dawa: Side, device_a: Device, staff_a: StaffMember) -> Sale:
    bag, kilo = units
    lines = ((kilo, "0.5", "1400"), (bag, "2", "61000"))
    return sold(dawa, device_a, staff_a, *lines, number="D1-0014", at=in_arusha(23, 12, 3))


def test_a_sales_page_has_its_receipt_its_products_and_how_it_was_paid(
    the_sale: Sale, dawa: Side, staff_a: StaffMember, baba: StaffMember
) -> None:
    # Written out whole, so nothing else is in the answer: no buying price and no floor, which are behind keys of their
    # own (02 §5). The products in the order the seller put them in.
    response = client_for(baba).get(page_of(the_sale.pk))

    assert response.status_code == 200
    assert response.json() == {
        "id": str(the_sale.pk),
        "number": "D1-0014",
        "made_at": "2026-12-23T09:03:00Z",
        "by": staff_a.display_name,
        "side": dawa.name,
        "total": "122700.00",
        "lines": [
            {
                "product": "Pumba ya mahindi",
                "unit": "Kilo",
                "quantity": "0.500",
                "unit_price": "1400.00",
                "total": "700.00",
            },
            {
                "product": "Pumba ya mahindi",
                "unit": "Mfuko 50 kg",
                "quantity": "2.000",
                "unit_price": "61000.00",
                "total": "122000.00",
            },
        ],
        "payments": [{"method": "cash", "amount": "122700.00"}],
    }


def test_a_sale_keeps_its_prices_and_its_page_after_the_product_changes(
    the_sale: Sale, units: tuple[SellingUnit, SellingUnit], baba: StaffMember
) -> None:
    # T4: the bag costs 70,000 from today, and then the shop stops selling pumba. What this customer paid stays as it
    # was, and the sale still opens.
    bag, _ = units
    before = client_for(baba).get(page_of(the_sale.pk))
    assert before.status_code == 200
    with shop_context(the_sale.shop_id):
        today = shop_today(bag.shop)
        set_price(bag, price_id=uuid.uuid7(), retail=Decimal("70000"), effective_from=today, by=None)
        bag.product.refresh_from_db()
        archive_product(bag.product, version=bag.product.version, reason="Mfano", by=None)

    assert client_for(baba).get(page_of(the_sale.pk)).json() == before.json()


def test_a_sale_of_a_side_not_theirs_is_not_found(
    sell: Sell, dawa: Side, vyakula: Side, staff_a: StaffMember, give_role: GiveRole
) -> None:
    # Dawa's manager, who also sells on Vyakula, opens Dawa's sale. Vyakula's answers as an id no shop has: the same
    # words, so nothing says that such a sale is there.
    give_role(staff_a, RoleTemplate.MANAGER, dawa)
    give_role(staff_a, RoleTemplate.SELLER, vyakula)
    ours, theirs = sell(dawa, "1000", in_arusha(23, 9)), sell(vyakula, "2000", in_arusha(23, 10))
    client = client_for(staff_a)

    hidden, never = client.get(page_of(theirs.pk)), client.get(page_of(uuid.uuid7()))

    assert client.get(page_of(ours.pk)).status_code == 200
    assert (hidden.status_code, hidden.json()) == (never.status_code, never.json())
    assert hidden.status_code == 404


def test_another_shops_sale_is_not_found(the_sale: Sale, baba: StaffMember, staff_client_b: APIClient) -> None:
    # The sale's real id opens it for its own shop's owner, and for shop B's, who holds every key there, it is nothing.
    assert client_for(baba).get(page_of(the_sale.pk)).status_code == 200
    assert staff_client_b.get(page_of(the_sale.pk)).status_code == 404


def test_a_seller_is_refused_even_her_own_sale(
    the_sale: Sale, dawa: Side, staff_a: StaffMember, give_role: GiveRole
) -> None:
    # She made it, and the paper is in the customer's hand; the office's pages are for the reports' readers (01 §6).
    give_role(staff_a, RoleTemplate.SELLER, dawa)

    assert client_for(staff_a).get(page_of(the_sale.pk)).status_code == 403
