"""apps/inventory/tests/test_batches_kept.py — a product's batches, and its base unit, are kept once its stock moves
(S2, S3, STK-1).

Whether a product tracks batches (`tracks_batches`) changes freely while it has no stock line, as a product added by
mistake as a drug is fixed. Once its stock has moved, change_product keeps it (product.batches_fixed): switched on, the
old lines with no lot would break S3; switched off, the lots' totals would stay with nobody to sell them.

Its base unit is kept too (product.base_unit_fixed): 500 kg in the book read later as 500 L would be wrong (S2). CAT-2
keeps it once a selling unit or a buying price counts in it; a product added by the system with neither (the demo
seed, a command) can still have stock, so a stock line keeps it as well.

The rules are catalog's, but their tests live here: it needs a stock line, and catalog's tests may not import this app,
which is a layer above (03 §5.1, ADR-0035).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.selectors import base_unit_fixed
from apps.catalog.services import StartingSide, add_product, change_product
from apps.core.tenancy import shop_context
from apps.inventory.models import MovementType
from apps.inventory.services import StockLine, find_or_add_batch, post_movements
from apps.shops.models import Shop, Side, StockLocation

pytestmark = pytest.mark.django_db


def _change(product: Product, *, tracks_batches: bool, base_unit: str | None = None) -> Product:
    # change_product with every other field as it is, by the system (None).
    with shop_context(product.shop):
        fresh = Product.objects.get(pk=product.pk)
        return change_product(
            fresh,
            version=fresh.version,
            name=fresh.name,
            other_names=fresh.other_names,
            base_unit=base_unit or fresh.base_unit_id,
            barcodes=fresh.barcodes,
            tracks_batches=tracks_batches,
            prescription_only=fresh.prescription_only,
            tags=[],
            by=None,
        )


@pytest.fixture
def pumba(shop_a: Shop, side_a: Side) -> Product:
    with shop_context(shop_a):
        return add_product(
            shop_a,
            product_id=uuid.uuid7(),
            name="Pumba ya mahindi",
            base_unit="kg",
            sides=[StartingSide(side_a)],
            by=None,
        )


def test_tracks_batches_changes_freely_before_stock_moves(pumba: Product) -> None:
    # Added as a drug by mistake, and fixed back, before any stock line: both pass.
    assert _change(pumba, tracks_batches=True).tracks_batches
    assert not _change(pumba, tracks_batches=False).tracks_batches


def test_tracks_batches_kept_once_stock_moves(pumba: Product, shop_a: Shop, side_a: Side) -> None:
    with shop_context(shop_a):
        shelf = StockLocation.objects.get(side=side_a, is_default=True)
        post_movements(
            type=MovementType.RECEIPT,
            lines=[StockLine(shelf, pumba, Decimal("500"))],
            source_type="test_document",
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )
    with pytest.raises(ValidationError) as refused:
        _change(pumba, tracks_batches=True)
    assert refused.value.error_dict["tracks_batches"][0].code == "product.batches_fixed"
    # The same value sent again is no change, and every other field still changes.
    with shop_context(shop_a):
        fresh = Product.objects.get(pk=pumba.pk)
        changed = change_product(
            fresh,
            version=fresh.version,
            name="Pumba ya mahindi safi",
            other_names=[],
            base_unit="kg",
            barcodes=[],
            tracks_batches=False,
            prescription_only=False,
            tags=[],
            by=None,
        )
    assert (changed.name, changed.tracks_batches) == ("Pumba ya mahindi safi", False)


def test_tracks_batches_kept_switched_on(shop_a: Shop, side_a: Side) -> None:
    # The other way: a tick dip with 20 L of lot LT-1 in the book. Switched off, the lot's total would stay with no
    # line able to sell it, as a product with no batches names none (S3).
    with shop_context(shop_a):
        dip = add_product(
            shop_a,
            product_id=uuid.uuid7(),
            name="Dawa ya kuogesha 1 L",
            base_unit="L",
            sides=[StartingSide(side_a)],
            by=None,
            tracks_batches=True,
        )
        lot = find_or_add_batch(
            dip, lot_number="LT-1", expiry_date=dt.date(2027, 6, 30), received_at=timezone.now(), by=None
        )
        shelf = StockLocation.objects.get(side=side_a, is_default=True)
        post_movements(
            type=MovementType.RECEIPT,
            lines=[StockLine(shelf, dip, Decimal("20"), batch=lot)],
            source_type="test_document",
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )
    with pytest.raises(ValidationError) as refused:
        _change(dip, tracks_batches=False)
    assert refused.value.error_dict["tracks_batches"][0].code == "product.batches_fixed"


def test_base_unit_kept_once_stock_moves(pumba: Product, shop_a: Shop, side_a: Side) -> None:
    # Pumba, added with no selling unit and no buying price, as the system may: before any stock line, kg → L passes;
    # once 500 kg are in the book, it is kept (S2).
    assert _change(pumba, tracks_batches=False, base_unit="L").base_unit_id == "L"
    _change(pumba, tracks_batches=False, base_unit="kg")
    with shop_context(shop_a):
        shelf = StockLocation.objects.get(side=side_a, is_default=True)
        post_movements(
            type=MovementType.RECEIPT,
            lines=[StockLine(shelf, pumba, Decimal("500"))],
            source_type="test_document",
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )
    with pytest.raises(ValidationError) as refused:
        _change(pumba, tracks_batches=False, base_unit="L")
    assert refused.value.error_dict["base_unit"][0].code == "product.base_unit_fixed"
    # Badilisha reads the same answer, and shows the unit as words (CAT-9).
    with shop_context(shop_a):
        assert base_unit_fixed(Product.objects.get(pk=pumba.pk))
