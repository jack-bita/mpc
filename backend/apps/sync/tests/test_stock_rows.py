"""apps/sync/tests/test_stock_rows.py — which of a shop's stock rows its laptops hold, and which fields (STK-2; 03 §6.1,
§6.4).

The counter shows what is on the shelf with no internet, from the laptop's own copy of the stock. Two lists make it,
each with the rows a laptop gets and the fields it may see (apps/sync/selectors.py, apps/sync/api/serializers.py):

    list            a laptop gets                                          not sent
    batch           every drug lot: its product, lot and expiry            its buying cost, supplier, first arrival
    stock_balance   every total, with its side, a total at 0 included      the stock book's lines, ever

Each list keeps its rows by their own state, as CAT-6's do: an archived product's batches and totals stay listed, and
the laptop leaves them out by their product. No list holds a buying cost (test_bootstrap_secrets.py).

Pumba ya mahindi is on Vyakula's shelf: 1,335.5 kg (E1's end), and Dawa ya kuogesha on Dawa's, 12 L of lot LT-1. Fake
data only: the repo is public (03 §10).
"""

import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from operator import itemgetter
from typing import Any

import pytest
from django.db.models import QuerySet
from django.utils import timezone
from rest_framework import serializers
from rest_framework.renderers import JSONRenderer

from apps.catalog.models import Product
from apps.catalog.services import archive_product
from apps.core.tenancy import ShopMismatch, shop_context
from apps.inventory.models import Batch, MovementType, StockBalance
from apps.inventory.services import StockLine, post_movements
from apps.shops.models import Shop, Side, StockLocation
from apps.shops.services import add_side
from apps.sync.api.serializers import BatchRecord, StockBalanceRecord
from apps.sync.selectors import batch_rows, stock_balance_rows
from apps.sync.tests.products import DOCUMENT, delivered, drug_in_stock, sold_product

pytestmark = pytest.mark.django_db

# Each list, as the registry names it: its rows and its fields.
LISTS: dict[str, tuple[Callable[[Shop], QuerySet[Any]], type[serializers.ModelSerializer[Any]]]] = {
    "batch": (batch_rows, BatchRecord),
    "stock_balance": (stock_balance_rows, StockBalanceRecord),
}


def sent(code: str, shop: Shop) -> list[dict[str, Any]]:
    # What a laptop of `shop` gets of one list, as JSON, which is all a laptop ever sees. Read inside the shop, as the
    # device's visit opens it (DeviceView).
    rows, record = LISTS[code]
    with shop_context(shop):
        data = record(rows(shop), many=True).data
    answer: list[dict[str, Any]] = json.loads(JSONRenderer().render(data))
    return answer


def ids(code: str, shop: Shop) -> set[str]:
    return {row["id"] for row in sent(code, shop)}


@pytest.fixture
def dawa(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="D", name="Dawa", by=None)


@pytest.fixture
def vyakula(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def pumba(shop_a: Shop, vyakula: Side) -> Product:
    return sold_product(shop_a, vyakula, "Pumba ya mahindi")


@pytest.fixture
def lot(shop_a: Shop, dawa: Side) -> Batch:
    # Dawa ya kuogesha's lot LT-1, bought at 9,000 a litre: a buying cost the laptop must never get.
    return drug_in_stock(shop_a, dawa, "Dawa ya kuogesha", cost=9000)


def test_every_batch_is_sent_without_its_cost(shop_a: Shop, lot: Batch) -> None:
    # The counter offers the soonest expiry first and asks an extra tap for an expired one (SALE-8, S3): it needs the
    # lot's product, number and expiry, and nothing the office keeps: its buying cost, its supplier, its first day.
    assert sent("batch", shop_a) == [
        {"id": str(lot.pk), "product": str(lot.product_id), "lot_number": "LT-1", "expiry_date": "2027-06-30"}
    ]


def test_every_total_is_sent_with_its_side(shop_a: Shop, vyakula: Side, pumba: Product, lot: Batch, dawa: Side) -> None:
    # E1's pumba on Vyakula's shelf, and the drug's lot on Dawa's: each total with the side its shelf is on, as a
    # laptop knows sides, not stock locations; the quantity as a string with its 3 places (ADR-0024).
    total = delivered(vyakula, pumba, "1335.5")
    with shop_context(shop_a):
        drug = StockBalance.objects.get(batch=lot)
    expected: list[dict[str, Any]] = [
        {
            "id": str(total.pk),
            "side": str(vyakula.pk),
            "location": str(total.location_id),
            "product": str(pumba.pk),
            "batch": None,
            "quantity": "1335.500",
        },
        {
            "id": str(drug.pk),
            "side": str(dawa.pk),
            "location": str(drug.location_id),
            "product": str(lot.product_id),
            "batch": str(lot.pk),
            "quantity": "12.000",
        },
    ]
    by_product = itemgetter("product")
    assert sorted(sent("stock_balance", shop_a), key=by_product) == sorted(expected, key=by_product)


def test_a_total_at_zero_is_sent(shop_a: Shop, vyakula: Side, pumba: Product) -> None:
    # The last 20 bags sold: the shelf is empty, and the laptop must read "kilo 0", not the 1,000 kg it had.
    total = delivered(vyakula, pumba, "1000")
    with shop_context(shop_a):
        post_movements(
            type=MovementType.SALE,
            lines=[StockLine(StockLocation.objects.get(pk=total.location_id), pumba, Decimal("-1000"))],
            source_type=DOCUMENT,
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )
    [row] = sent("stock_balance", shop_a)
    assert (row["id"], row["quantity"]) == (str(total.pk), "0.000")


def test_an_archived_products_stock_stays(shop_a: Shop, lot: Batch) -> None:
    # Archiving the drug writes a line for the product alone: its lot and its total stay listed, so a laptop filled
    # while it was archived has them when it comes back. The laptop leaves them out by their product (CAT-1's note).
    with shop_context(shop_a):
        drug = Product.objects.get(pk=lot.product_id)
        archive_product(drug, version=drug.version, reason="haiuzwi tena", by=None)
    assert ids("batch", shop_a) == {str(lot.pk)}
    assert len(sent("stock_balance", shop_a)) == 1


@pytest.mark.parametrize("code", list(LISTS))
def test_each_list_keeps_to_its_own_shop(code: str, shop_a: Shop, lot: Batch, shop_b: Shop) -> None:
    # Shop B has stock of its own; shop A's laptops never get it, nor B's laptops A's (T1).
    with shop_context(shop_b):
        side = add_side(shop=shop_b, code="P", name="Pembejeo", by=None)
    drug_in_stock(shop_b, side, "Dawa ya Jirani", lot="LT-JIRANI")

    a_rows, b_rows = ids(code, shop_a), ids(code, shop_b)
    assert a_rows and b_rows
    assert not a_rows & b_rows


@pytest.mark.parametrize("code", list(LISTS))
def test_each_list_is_read_only_inside_its_own_shop(code: str, shop_a: Shop, shop_b: Shop) -> None:
    # T1: with another shop open, the guard would hide shop A's rows and a laptop would get an empty list without a
    # word. Refused loudly instead, as the other lists are.
    rows, _record = LISTS[code]
    with shop_context(shop_b), pytest.raises(ShopMismatch):
        rows(shop_a)
