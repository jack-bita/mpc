"""apps/sync/tests/products.py — a product with one row of each of the product list's tables, for the sync tests that
need every list a laptop keeps to hold something (CAT-6). Tests only.

A shop sells it on one side, tagged, by one kipimo with today's price, all added by the system through the catalog's
services, as the app adds them. Fake data only: the repo is public (03 §10).
"""

import uuid
from decimal import Decimal

from apps.catalog.models import Product, TagGroup
from apps.catalog.services import NewUnit, StartingSide, add_product_with_units, add_tag
from apps.core.tenancy import shop_context
from apps.shops.models import Shop, Side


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
