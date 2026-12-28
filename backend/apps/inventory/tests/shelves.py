"""apps/inventory/tests/shelves.py — goods on the made-up shop's shelves, for the tests of the stock's routes: what is
left on a side (STK-10) and what expires soon (STK-11). Tests only.

Everything goes in as the app does it: a product through the catalog's services, its goods through the stock book's own,
so the book and its totals move together (S1). Who asks is in conftest.py. Fake data only: the repo is public (03 §10).
"""

import datetime as dt
import uuid
from collections.abc import Iterable
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Product, TagGroup
from apps.catalog.services import StartingSide, add_product, add_selling_unit, add_tag
from apps.core.tenancy import shop_context
from apps.inventory.models import MovementType
from apps.inventory.services import StockLine, find_or_add_batch, post_movements
from apps.people.models import StaffMember
from apps.shops.models import Side, StockLocation


def client_for(staff: StaffMember) -> APIClient:
    # The office, logged in as `staff` with the roles they hold, and no more: the shared staff clients hold every key,
    # so they can't show who is refused.
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)  # type: ignore[arg-type]
    return client


def product(
    name: str,
    *sides: Side,
    unit: str = "kg",
    sold_as: Iterable[tuple[str, str, str]] = (),
    lots: bool = False,
    tag: str | None = None,
) -> Product:
    # A product of the sides' shop, with its vipimo as (size, word for one, word for many), the first its default.
    with shop_context(sides[0].shop_id):
        shop = sides[0].shop
        tags = [] if tag is None else [add_tag(shop, tag_id=uuid.uuid7(), group=TagGroup.USE, name=tag, by=None)]
        item = add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit=unit,
            sides=[StartingSide(side) for side in sides],
            tags=tags,
            tracks_batches=lots,
            by=None,
        )
        for factor, one, many in sold_as:
            add_selling_unit(
                item,
                unit_id=uuid.uuid7(),
                name=f"{one} {factor}",
                word_one=one,
                word_many=many,
                factor=Decimal(factor),
                is_weighed=one == "kilo",
                by=None,
            )
        return item


def moves(
    item: Product,
    side: Side,
    quantity: str,
    *,
    lot: str | None = None,
    ends: dt.date | None = None,
    type: MovementType = MovementType.RECEIPT,
) -> None:
    # Goods in, or out, through the stock's own service, so the book and its totals move together.
    with shop_context(item.shop_id):
        batch = (
            None
            if lot is None
            else find_or_add_batch(
                item,
                lot_number=lot,
                expiry_date=ends,
                received_at=timezone.now(),
                by=None,
                unit_cost=Decimal(98765),
            )
        )
        post_movements(
            type=type,
            lines=[StockLine(StockLocation.objects.get(side=side, is_default=True), item, Decimal(quantity), batch)],
            source_type="test_document",
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )


def sold(item: Product, side: Side, quantity: str, *, lot: str | None = None, ends: dt.date | None = None) -> None:
    moves(item, side, f"-{quantity}", lot=lot, ends=ends, type=MovementType.SALE)
