"""apps/inventory/tests/test_batches_kept.py — a product's batches are kept once its stock moves (S3, STK-1).

Whether a product tracks batches (`tracks_batches`) changes freely while it has no stock line, as a product added by
mistake as a drug is fixed. Once its stock has moved, change_product keeps it (product.batches_fixed): switched on, the
old lines with no lot would break S3; switched off, the lots' totals would stay with nobody to sell them.

The rule is catalog's, but its test lives here: it needs a stock line, and catalog's tests may not import this app,
which is a layer above (03 §5.1, ADR-0035).
"""

import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product, change_product
from apps.core.tenancy import shop_context
from apps.inventory.models import MovementType
from apps.inventory.services import StockLine, post_movements
from apps.shops.models import Shop, Side, StockLocation

pytestmark = pytest.mark.django_db


def _change(product: Product, *, tracks_batches: bool) -> Product:
    # change_product with every other field as it is, by the system (None).
    with shop_context(product.shop):
        fresh = Product.objects.get(pk=product.pk)
        return change_product(
            fresh,
            version=fresh.version,
            name=fresh.name,
            other_names=fresh.other_names,
            base_unit=fresh.base_unit_id,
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
