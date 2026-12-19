"""apps/sync/tests/test_stock_pull.py — a stock change reaches the laptops at their next pull (STK-2; 03 §6.4).

A posting, a reversal and a new lot each write their line in the shop's change log (apps/inventory/services.py), and
the pull sends the record as it is now: the total after the sale, the lot as the delivery added it. Two sales of pumba
at the same second take turns on the product's lock (STK-1), and the second's line is numbered after the first's, so a
laptop that applies a page in order ends with the server's own total.

Pumba ya mahindi is on Dawa's shelf, counted in kg. Fake data only: the repo is public (03 §10).
"""

import json
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.renderers import JSONRenderer

from apps.catalog.models import Product
from apps.catalog.services import write_units
from apps.core.changes import ChangeNumbers, recording_changes
from apps.core.tenancy import shop_context
from apps.inventory.models import MovementType, StockBalance
from apps.inventory.services import StockLine, post_movements, reverse_movement
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side, StockLocation
from apps.shops.services import add_side
from apps.sync import pull
from apps.sync.tests.products import DOCUMENT, delivered, drug_in_stock, sold_product
from tests.change_log import last_line
from tests.concurrency import in_another_transaction, wait_until_someone_waits_for_me

pytestmark = pytest.mark.django_db


def pulled(shop: Shop, cursor: int) -> dict[str, Any]:
    # One page of the pull for a device of `shop` at `cursor`, as JSON, which is all a device ever sees.
    with shop_context(shop):
        answer = pull.page(shop, cursor)
    page: dict[str, Any] = json.loads(JSONRenderer().render(answer))
    return page


def sold(shelf: StockLocation, product: Product, quantity: str) -> None:
    # A made-up sale of `quantity` (in the base unit) from `shelf`, as the system.
    with shop_context(shelf.shop_id):
        post_movements(
            type=MovementType.SALE,
            lines=[StockLine(shelf, product, Decimal(quantity))],
            source_type=DOCUMENT,
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )


@pytest.fixture
def dawa(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="D", name="Dawa", by=None)


def test_a_posting_reaches_the_laptop_at_the_next_pull(shop_a: Shop, dawa: Side) -> None:
    # 500 kg on the shelf, then a sale of 3 bags (−150 kg) on another laptop: the next pull brings the total as it is
    # now, 350 kg, never the book's line.
    pumba = sold_product(shop_a, dawa, "Pumba ya mahindi")
    total = delivered(dawa, pumba, "500")
    start = last_line(shop_a)
    with shop_context(shop_a):
        shelf = StockLocation.objects.get(pk=total.location_id)
    sold(shelf, pumba, "-150")

    page = pulled(shop_a, start)
    assert [(change["entity"], change["id"], change["op"]) for change in page["changes"]] == [
        ("stock_balance", str(total.pk), "upsert")
    ]
    assert page["changes"][0]["data"]["quantity"] == "350.000"
    assert page["changes"][0]["data"]["side"] == str(dawa.pk)


def test_a_reversal_and_a_new_lot_reach_the_laptop(shop_a: Shop, dawa: Side, staff_a: StaffMember) -> None:
    # A sale booked by mistake is put back, and a delivery brings a new lot of the dip: both reach the laptop.
    pumba = sold_product(shop_a, dawa, "Pumba ya mahindi")
    total = delivered(dawa, pumba, "500")
    with shop_context(shop_a):
        shelf = StockLocation.objects.get(pk=total.location_id)
    sold(shelf, pumba, "-150")
    start = last_line(shop_a)
    with shop_context(shop_a):
        wrong = pumba.stock_movements.get(type=MovementType.SALE)
        reverse_movement(wrong, reason="mteja hakuchukua", by=staff_a)
    lot = drug_in_stock(shop_a, dawa, "Dawa ya kuogesha")

    page = pulled(shop_a, start)
    changes = {(change["entity"], change["id"]): change["data"] for change in page["changes"]}
    assert changes[("stock_balance", str(total.pk))]["quantity"] == "500.000"
    assert changes[("batch", str(lot.pk))]["lot_number"] == "LT-1"


@pytest.mark.django_db(transaction=True)
def test_two_posts_at_once_leave_the_laptop_the_servers_total(shop_a: Shop, dawa: Side) -> None:
    # Two laptops sell pumba from the same shelf at the same second, each sale in its own block, as a sale document
    # posts (SALE-2): the second waits on the product's lock (STK-1), then posts. Each save writes its own line for the
    # total, numbered as it commits, so the second's comes after the first's; a laptop that applies the page in order
    # keeps the last, 500 − 50 − 20 = 430, the server's own total. A page sends each record as it is now, so both lines
    # carry 430: what proves the order is each save's own number, which its block hands back (ChangeNumbers).
    write_units()  # a transaction test runs after tests that empty every table, units included (write_units)
    pumba = sold_product(shop_a, dawa, "Pumba ya mahindi")
    total = delivered(dawa, pumba, "500")
    with shop_context(shop_a):
        shelf = StockLocation.objects.get(pk=total.location_id)
    start = last_line(shop_a)

    def second() -> ChangeNumbers:
        # Another connection opens no shop of its own (tests/concurrency.py): the sale opens it, then its block.
        with shop_context(shop_a), recording_changes(shop_a) as numbers:
            sold(shelf, pumba, "-20")
        return numbers

    with shop_context(shop_a), recording_changes(shop_a) as first:
        sold(shelf, pumba, "-50")
        thread, ended = in_another_transaction(second)
        # The first holds the product's lock until it commits: the second must be waiting for it now.
        wait_until_someone_waits_for_me()
    thread.join()
    [then] = ended
    assert isinstance(then, ChangeNumbers), then

    first_number, second_number = first.last, then.last
    assert first_number is not None and second_number is not None  # each sale took its numbers
    assert first_number < second_number

    page = pulled(shop_a, start)
    lines = [(change["seq"], change["id"]) for change in page["changes"] if change["entity"] == "stock_balance"]
    # One line per save, the first sale's first: neither save's line is missing, and their order is the commits'.
    assert lines == [(first_number, str(total.pk)), (second_number, str(total.pk))]
    laptop: dict[str, str] = {}
    for change in page["changes"]:  # in order, as the laptop applies a page (pull.ts)
        laptop[change["id"]] = change["data"]["quantity"]
    with shop_context(shop_a):
        server = StockBalance.objects.get(pk=total.pk).quantity
    assert server == Decimal("430")
    assert laptop == {str(total.pk): "430.000"}
