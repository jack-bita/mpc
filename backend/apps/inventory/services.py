"""apps/inventory/services.py — every write to the stock tables (02 §7, 03 §5.5): batches now, the stock book and its
totals next (STK-1).

find_or_add_batch gives the one row of a drug's lot, adding it the first time a delivery (STK-3) or the opening count
(STK-7) brings it.

No route calls these yet, so none asks a permission key: each document's card asks who may (a delivery's
stock.receive) before it calls them, inside its own transaction. Each still checks that every row it links to is the
shop's (T1), as a bug in the calling code must fail loudly, never write across shops.
"""

import datetime as dt
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import Product
from apps.core.tenancy import ShopMismatch, current_shop
from apps.inventory.models import Batch
from apps.people.models import StaffMember


def find_or_add_batch(
    product: Product,
    *,
    lot_number: str,
    expiry_date: dt.date | None,
    received_at: dt.datetime,
    by: StaffMember | None,
    supplier: str = "",
    unit_cost: Decimal | None = None,
) -> Batch:
    """The batch of `product` with this lot and expiry (02 §7): Dawa ya kuogesha, lot LT-2026-07, expiring 30 Jun 2027.
    Found whatever the lot's letter case and the spaces around it; an unknown expiry (None) is one batch too. Added the
    first time, with `supplier`, `unit_cost` (per base unit, whole shillings; None: unknown) and `received_at` as its
    first facts; found again, it comes back as first written, and the later values are not used. `by`: who brings it,
    None for the system. Read inside the product's shop. Refuses a product that tracks no batches
    (batch.product_without_batches), no lot (batch.lot_blank) and a cost that isn't whole shillings above 0
    (batch.cost_invalid); a product or a person of another shop is a server error (T1)."""
    # T1 first, before anything is read: a row of another shop here is a bug in the calling code.
    if product.shop_id != current_shop():
        raise ShopMismatch("find_or_add_batch was given a product of another shop.")
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("find_or_add_batch was given a person of another shop.")
    # S3: only a product that tracks batches has them. Pumba has none: its stock lines name no batch.
    if not product.tracks_batches:
        raise ValidationError(
            {
                "product": ValidationError(
                    "Only a product that tracks batches has batches.", code="batch.product_without_batches"
                )
            }
        )
    batch = Batch(
        shop_id=product.shop_id,
        product=product,
        lot_number=lot_number,
        expiry_date=expiry_date,
        supplier=supplier,
        unit_cost=unit_cost,
        first_received_at=received_at,
        created_by=by,
    )
    # The table's checks, which also trim the lot, so the lookup below reads the lot as it is kept. Its unique rule is
    # left out here: a lot already there is no mistake, it is the row to give back.
    batch.full_clean(validate_constraints=False)
    found = _existing(batch)
    if found is not None:
        return found
    try:
        # A savepoint of its own: two deliveries bringing the same new lot at the same second both find nothing above,
        # and the second insert meets the database's unique rule. Only this part goes back, and the first one's row,
        # committed by then, is read and given back, so the caller's transaction goes on.
        with transaction.atomic():
            batch.save(force_insert=True)
    except IntegrityError:
        found = _existing(batch)
        if found is None:
            # Another rule broke, not the lot's: a bug, said as it is.
            raise
        return found
    return batch


def _existing(batch: Batch) -> Batch | None:
    # The row with this product, lot and expiry, as the unique rule compares them: the lot in capitals (iexact is
    # UPPER(...) = UPPER(...) in PostgreSQL, the rule's own expression, so its index answers), an unknown expiry equal
    # to another unknown one.
    rows = Batch.objects.filter(product_id=batch.product_id, lot_number__iexact=batch.lot_number)
    if batch.expiry_date is None:
        rows = rows.filter(expiry_date__isnull=True)
    else:
        rows = rows.filter(expiry_date=batch.expiry_date)
    return rows.first()
