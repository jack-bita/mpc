"""apps/sync/tests/products.py — a product with one row of each of the product list's tables, for the sync tests that
need every list a laptop keeps to hold something (CAT-6), and stock on a side's shelf, a drug's lot included, for the
stock's two lists (STK-2). Tests only.

A shop sells it on one side, tagged, by one kipimo with today's price, all added by the system through the catalog's
services, as the app adds them; its stock comes in by a delivery posted through the stock book (STK-1). Fake data only:
the repo is public (03 §10).
"""

import datetime as dt
import uuid
from decimal import Decimal

from django.utils import timezone

from apps.catalog.models import Product, TagGroup
from apps.catalog.services import NewUnit, StartingSide, add_product, add_product_with_units, add_tag
from apps.core.tenancy import shop_context
from apps.inventory.models import Batch, MovementType, StockBalance
from apps.inventory.services import StockLine, find_or_add_batch, post_movements
from apps.shops.models import Shop, Side, StockLocation

# A test-only document the deliveries below come from: the first real ones come with STK-3 and STK-7.
DOCUMENT = "test_document"


def sold_product(shop: Shop, side: Side, name: str, *, retail: int = 1400) -> Product:
    """`name`, sold on `side` of `shop`, tagged with a tag of its own, by the kilo at `retail` from today."""
    with shop_context(shop):
        tag = add_tag(shop, tag_id=uuid.uuid7(), group=TagGroup.USE, name=f"Lebo ya {name}", by=None)
        return add_product_with_units(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side)],
            units=[
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Kilo",
                    word_one="kilo",
                    word_many="kilo",
                    factor=Decimal(1),
                    retail=Decimal(retail),
                )
            ],
            tags=[tag],
            by=None,
        )


def delivered(side: Side, product: Product, quantity: str, *, batch: Batch | None = None) -> StockBalance:
    """`quantity` of `product` (in its base unit) brought to `side`'s shelf by a made-up delivery, as the system: its
    total, as it is after."""
    with shop_context(side.shop_id):
        shelf = StockLocation.objects.get(side=side, is_default=True)
        post_movements(
            type=MovementType.RECEIPT,
            lines=[StockLine(shelf, product, Decimal(quantity), batch=batch)],
            source_type=DOCUMENT,
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )
        return StockBalance.objects.get(location=shelf, product=product, batch=batch)


def drug_in_stock(shop: Shop, side: Side, name: str, *, lot: str = "LT-1", cost: int | None = None) -> Batch:
    """`name`, a drug in litres that tracks batches, sold on `side`, with 12 L of lot `lot` on its shelf, expiring 30
    Jun 2027, bought at `cost` a litre (None: unknown). Its batch."""
    with shop_context(shop):
        drug = add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="L",
            sides=[StartingSide(side)],
            tracks_batches=True,
            by=None,
        )
        batch = find_or_add_batch(
            drug,
            lot_number=lot,
            expiry_date=dt.date(2027, 6, 30),
            received_at=timezone.now(),
            by=None,
            unit_cost=None if cost is None else Decimal(cost),
        )
    delivered(side, drug, "12", batch=batch)
    return batch
