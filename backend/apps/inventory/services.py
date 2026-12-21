"""apps/inventory/services.py — every write to the stock tables (02 §7, 03 §5.5): batches, the stock book and its
totals (STK-1).

find_or_add_batch gives the one row of a drug's lot, adding it the first time a delivery (STK-3) or the opening count
(STK-7) brings it. post_movements is the one way stock moves: it writes a document's lines to the book and adds each
to its total, in one transaction, so the two never disagree (S1). reverse_movement fixes a wrong line by a new one that
undoes it, as a line is never changed (T2, S4).

No route calls these yet, so none asks a permission key: each document's card asks who may (a delivery's
stock.receive) before it calls them. Each still checks that every row it links to is the shop's (T1), as a bug in the
calling code must fail loudly, never write across shops.

The laptops keep a copy of the totals and the batches (STK-2), and learn what changed from the shop's change log
(apps/core/changes.py). So each service saves inside recording_changes(shop) and names every total and batch it changes
(record_change). A document that calls them opens its own recording_changes(shop) block around all of them (a sale's,
SALE-2; a delivery's find_or_add_batch then post_movements, STK-3), which they join, so its numbers come once, at its
end, the last lock of the posting (03 §5.5). Never a plain transaction.atomic() around them: inside one, each service's
block would take the shop's change counter at its own end and hold it until the outer commit, while the next service
waits for a product's lock that a sale holds, and that sale waits for the counter: a deadlock.
"""

import datetime as dt
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.catalog.models import MONEY_TOP, QUANTITY_TOP, Product, whole_above_zero
from apps.core.changes import record_change, recording_changes
from apps.core.tenancy import ShopMismatch, current_shop
from apps.core.type_codes import TYPE_CODE_MAX_LENGTH, TYPE_CODE_SHAPE
from apps.inventory.models import (
    EITHER_WAY,
    NEEDS_A_REASON,
    REASON_MAX_LENGTH,
    STOCK_IN,
    Batch,
    MovementType,
    StockBalance,
    StockMovement,
)
from apps.people.models import StaffMember
from apps.shops.models import StockLocation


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
    None for the system. Read inside the product's shop; joins the caller's recording_changes(shop) block, never a
    plain atomic() (see above). Refuses a product that tracks no batches
    (batch.product_without_batches), no lot (batch.lot_blank) and a cost that isn't whole shillings above 0
    (batch.cost_invalid); a product or a person of another shop is a server error (T1)."""
    # T1 first, before anything is read: a row of another shop here is a bug in the calling code.
    if product.shop_id != current_shop():
        raise ShopMismatch("find_or_add_batch was given a product of another shop.")
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("find_or_add_batch was given a person of another shop.")
    with recording_changes(product.shop_id):
        # The product read again and locked until the commit, as a posting locks it (_lock_products): Meneja switching
        # its batches off at this very moment (change_product) either comes first, and is seen below, or waits for
        # this batch's document, whose stock lines then keep it (batches_fixed). Two deliveries bringing the same new
        # lot take turns here too, so the second finds the first one's row.
        fresh = _lock_products([product])[product.pk]
        # S3: only a product that tracks batches has them. Pumba has none: its stock lines name no batch.
        if not fresh.tracks_batches:
            raise ValidationError(
                {
                    "product": ValidationError(
                        "Only a product that tracks batches has batches.", code="batch.product_without_batches"
                    )
                }
            )
        batch = Batch(
            shop_id=fresh.shop_id,
            product=fresh,
            lot_number=lot_number,
            expiry_date=expiry_date,
            supplier=supplier,
            unit_cost=unit_cost,
            first_received_at=received_at,
            created_by=by,
        )
        # The table's checks, which also trim the lot, so the lookup below reads the lot as it is kept. Its unique rule
        # is left out here: a lot already there is no mistake, it is the row to give back.
        batch.full_clean(validate_constraints=False)
        found = _existing(batch)
        if found is not None:
            return found
        try:
            # A savepoint of its own, the last guard behind the product's lock: should a second insert of the same lot
            # ever meet the database's unique rule (a caller that came in some other way), only this part goes back,
            # and the first one's row is read and given back, so the caller's transaction goes on.
            with transaction.atomic():
                batch.save(force_insert=True)
        except IntegrityError:
            found = _existing(batch)
            if found is None:
                # Another rule broke, not the lot's: a bug, said as it is.
                raise
            return found
        # The laptops hear of the new lot (STK-2): named after the savepoint above, at the block's own level, as a line
        # is never taken back (SYNC-1). A lot found again changed nothing, so it writes no line.
        record_change(batch)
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


@dataclass(frozen=True)
class StockLine:
    """One line a document posts: how much of `product` came into or left `location`, in its base unit (S2), signed
    (+ in, − out). `batch`: the lot, for a product that tracks batches, and only then (S3). `unit_cost`: the buying
    price per base unit the document copies onto it (T4), whole shillings; None: unknown."""

    location: StockLocation
    product: Product
    quantity: Decimal
    batch: Batch | None = None
    unit_cost: Decimal | None = None


def post_movements(
    *,
    type: MovementType,
    lines: Sequence[StockLine],
    source_type: str,
    source_id: uuid.UUID,
    occurred_at: dt.datetime,
    by: StaffMember | None,
    reason: str = "",
) -> list[StockMovement]:
    """Write a document's stock lines to the book, each added to its total, all or nothing (03 §5.5): a sale's 3 bags
    of pumba, −150 kg from Vyakula's shelf. One type for every line, as a document is one kind of action. `source_type`
    and `source_id`: the document, by its type code (apps/core/links.py) and its id. `occurred_at`: when it happened,
    which may be before now. `by`: who records it, None for the system. `reason`: why, for a loss and an adjustment
    (S4). Read inside the shop; joins the caller's recording_changes(shop) block, never a plain atomic() (see above).
    Refuses, each with its code, a quantity that isn't a
    Decimal with at most 3 places (stock.quantity_invalid), a quantity of 0 (stock.quantity_zero), a sign the type
    doesn't take (stock.wrong_sign), a loss or an adjustment with no reason or no name (stock.reason_required), a
    buying price that isn't whole shillings above 0 (stock.cost_invalid), a drug's line with no lot
    (stock.batch_required), a lot on a product with none (stock.batch_not_tracked) or of another product
    (stock.batch_other_product); and what the columns can't keep: a type R1 doesn't post (stock.type_unknown), a reason
    past 500 letters (stock.reason_too_long), a document code past 40 (stock.source_type_invalid). A row of another
    shop is a server error (T1). Never refuses for going below 0 (D10). No lines: nothing is written, as a document
    with no stock in it may call all the same. Returns the lines as saved, in the order given."""
    # A reversal names the line it fixes, which a document's lines don't: it has its own service.
    if type == MovementType.REVERSAL:
        raise ValueError("Post a reversal with reverse_movement, which names the line it fixes.")
    # Only R1's types: R2's (a transfer, production) come with their cards and the table's rule widened with them.
    if type not in MovementType.values:
        raise ValidationError("This is not a kind of stock line the shop posts.", code="stock.type_unknown")
    reason = _checked_reason(type, reason, by)
    _check_source(source_type)
    # T1 first, before any row is locked: a row of another shop is a bug in the calling code. The open shop and who
    # records are checked before the lines, so a document with none still fails closed: NoShopSelected with no shop
    # open, a person of another shop refused (CORE-2).
    shop = current_shop()  # NoShopSelected with no shop open
    if by is not None and by.shop_id != shop:
        raise ShopMismatch("post_movements was given a person of another shop.")
    for line in lines:
        _check_shop(line, by)
    # Nothing to post: no block, so no shop's counter is touched for a document with no stock in it.
    if not lines:
        return []
    with recording_changes(lines[0].product.shop_id):
        products = _lock_products(lines)
        # Every other rule of every line before anything is written, against each product as it is under the lock.
        for line in lines:
            _check_line(type, line, products[line.product.pk])
        saved = []
        for line in lines:
            movement = StockMovement(
                shop_id=line.product.shop_id,
                location=line.location,
                product=line.product,
                batch=line.batch,
                quantity=line.quantity,
                type=type,
                unit_cost=line.unit_cost,
                occurred_at=occurred_at,
                source_type=source_type,
                source_id=source_id,
                reason=reason,
                created_by=by,
            )
            # A new line, never an update: the book only grows (T2).
            movement.save(force_insert=True)
            # In the same transaction as its line, so the book and its total are saved together or not at all (S1).
            _add_to_total(line)
            saved.append(movement)
        _record_totals(lines)
    return saved


def reverse_movement(movement: StockMovement, *, reason: str, by: StaffMember | None) -> StockMovement:
    """Fix a wrong line of the stock book (S4, T2): a new `reversal` line with the opposite quantity, at the same place,
    product and lot, with the same buying price and document, that points at it (`reverses`), and its total put back, in
    one transaction. 3 bags of pumba booked sold by mistake (−150 kg) get +150 kg. Dated now, when the fix is made, so a
    day already reported keeps its numbers. `reason`: why; `by`: who fixes it, never the system alone (S4). Read inside
    the line's shop; joins the caller's recording_changes(shop) block, never a plain atomic() (see above). Refuses no
    reason or no name (stock.reason_required), a line reversed already (stock.reversed_already) and a reversal
    (stock.reversal_reversed): the right line is posted again instead. A line or a person of another shop is a server
    error (T1). Returns the reversal as saved."""
    # T1 first: a line or a person of another shop here is a bug in the calling code.
    if movement.shop_id != current_shop():
        raise ShopMismatch("reverse_movement was given a line of another shop.")
    if by is not None and by.shop_id != movement.shop_id:
        raise ShopMismatch("reverse_movement was given a person of another shop.")
    reason = _checked_reason(MovementType.REVERSAL, reason, by)
    # A fix of a fix would make the book read in circles: post the right line again instead.
    if movement.type == MovementType.REVERSAL:
        raise ValidationError(
            "A reversal is never reversed: post the right line again.", code="stock.reversal_reversed"
        )
    # The fix is the wrong line's mirror: its total goes back by exactly what the line took or gave.
    line = StockLine(
        movement.location, movement.product, -movement.quantity, batch=movement.batch, unit_cost=movement.unit_cost
    )
    with recording_changes(movement.shop_id):
        # The product's lock, as a posting takes it: two people fixing the same line at once take turns, and the second
        # sees the first's fix below, never a second one.
        _lock_products([line])
        if StockMovement.objects.filter(reverses=movement).exists():
            raise ValidationError("This stock line is fixed already.", code="stock.reversed_already")
        reversal = StockMovement(
            shop_id=movement.shop_id,
            location=movement.location,
            product=movement.product,
            batch=movement.batch,
            quantity=line.quantity,
            type=MovementType.REVERSAL,
            unit_cost=movement.unit_cost,
            occurred_at=timezone.now(),
            source_type=movement.source_type,
            source_id=movement.source_id,
            reason=reason,
            created_by=by,
            reverses=movement,
        )
        # A new line, never an update (T2); the database's own rule (inventory_stockmovement_reversed_once) is the last
        # guard behind the check above.
        reversal.save(force_insert=True)
        _add_to_total(line)
        _record_totals([line])
    return reversal


def _add_to_total(line: StockLine) -> None:
    # One line's quantity added to its total (S1), without ever reading the total first: two sales at the same second
    # must both count, where "read 100, write 100 − 50" would let the second sale overwrite the first (a lost update,
    # STK-1's lesson). Two statements, each atomic in PostgreSQL, with no SQL by hand (RAW_SQL,
    # backend/tests/sweep_lists.py).
    key = {"location": line.location, "product": line.product, "batch": line.batch}
    # 1. The total's row, at 0 if it is new: INSERT … ON CONFLICT DO NOTHING. A row there already is left as it is; one
    #    another transaction is inserting right now makes this wait for that one's commit, and then leaves it too, so a
    #    product's first two lines at once still make one row (its unique rule, inventory_stockbalance_one_per_key).
    StockBalance.objects.bulk_create(
        [StockBalance(shop_id=line.product.shop_id, quantity=Decimal(0), **key)], ignore_conflicts=True
    )
    # 2. The adding, done by PostgreSQL: UPDATE … SET quantity = quantity + q. It locks the row until the commit, so a
    #    second sale's update waits, then adds to the total the first one left. A line with no batch finds the row
    #    whose batch is empty (batch=None is IS NULL).
    StockBalance.objects.filter(**key).update(quantity=F("quantity") + line.quantity)


def _record_totals(lines: Sequence[StockLine]) -> None:
    # Name each total the lines changed, so the laptops pull it (STK-2). _add_to_total never reads a total (its test
    # pins that), so the ids are read here, once for the whole document, after every line is added: each row is locked
    # by this transaction's own update by then, and only its id is read, never its quantity to write back. Two lines of
    # the same total are one row, which the block names once. By id, so a document's totals take their numbers in the
    # same order each time, whatever order PostgreSQL reads the rows in.
    keys = Q()
    for line in lines:
        keys |= Q(location=line.location, product=line.product, batch=line.batch)
    for total in StockBalance.objects.filter(keys).only("pk", "shop").order_by("pk"):
        record_change(total)


def _checked_reason(type: MovementType, reason: str, by: StaffMember | None) -> str:
    # S4: a loss and an adjustment (and a reversal, reverse_movement) say why and who. Trimmed, so spaces alone are no
    # reason; None, the system, is no name.
    reason = (reason or "").strip()
    if type in NEEDS_A_REASON and (not reason or by is None):
        raise ValidationError(
            "A loss, an adjustment and a reversal need a reason and who records it.", code="stock.reason_required"
        )
    # As long as the column keeps (StockMovement.reason): a person types it at the loss button (STK-6).
    if len(reason) > REASON_MAX_LENGTH:
        raise ValidationError(
            f"A stock line's reason is {REASON_MAX_LENGTH} letters at most.", code="stock.reason_too_long"
        )
    return reason


def _check_source(source_type: str) -> None:
    # The document's code, in the shape the table keeps (apps/core/type_codes.py). Its own card adds its code to
    # LINK_TYPES; until then a test-only one stands in.
    if len(source_type) > TYPE_CODE_MAX_LENGTH or not re.fullmatch(TYPE_CODE_SHAPE, source_type):
        raise ValidationError("A stock line's document code is not a type code.", code="stock.source_type_invalid")


def _check_shop(line: StockLine, by: StaffMember | None) -> None:
    # T1: the line's place, product and lot, and who records it, are the open shop's.
    shop = current_shop()
    if line.location.shop_id != shop or line.product.shop_id != shop:
        raise ShopMismatch("post_movements was given a place or a product of another shop.")
    if line.batch is not None and line.batch.shop_id != shop:
        raise ShopMismatch("post_movements was given a batch of another shop.")
    if by is not None and by.shop_id != shop:
        raise ShopMismatch("post_movements was given a person of another shop.")


def _a_quantity(quantity: object) -> bool:
    # A quantity as the stock book keeps it (numeric(14,3)): a finite Decimal, below QUANTITY_TOP either way, with no
    # 4th place ("1.5000" is fine: its 4th place is 0). The top is checked first, and quantize works with 40 digits,
    # whatever the caller's thread has set: at 5, 1,234.567 kg couldn't be written with three places, and the check
    # raised (SALE-2's review).
    return (
        isinstance(quantity, Decimal)
        and quantity.is_finite()
        and abs(quantity) < QUANTITY_TOP
        and quantity == quantity.quantize(Decimal("0.001"), context=Context(prec=40))
    )


def _lock_products(lines: Sequence[StockLine] | Sequence[Product]) -> dict[uuid.UUID, Product]:
    # The products the lines name (or the products given, find_or_add_batch), read again and locked until the commit,
    # by id. Meneja switching a product's batches on at the very moment its first line posts (change_product) must
    # wait for this posting, or this posting for that change: whichever comes second sees the other, so the book never
    # holds a line its product's batches deny (S3). FOR NO KEY UPDATE, the lock change_product's editing() takes too,
    # so the two meet. The cost: every posting of the same product takes turns with this one, from any shelf and any
    # lot, until the caller's whole transaction commits (a sale's, with its payment), not only this function; a sale of
    # other products doesn't wait. In the order of their ids, so two documents with the same products in another order
    # take turns, instead of each holding what the other needs (a deadlock); a caller that locks other rows too (a
    # drawer's session, a contact's debts) takes them in 03 §5.5's order.
    ids = sorted({row.pk if isinstance(row, Product) else row.product.pk for row in lines})
    rows = Product.objects.select_for_update(no_key=True).filter(pk__in=ids).order_by("pk")
    return {product.pk: product for product in rows}


def _check_line(type: MovementType, line: StockLine, product: Product) -> None:
    # Every other rule of one line, before anything is written, so a refused document writes nothing. `product`: the
    # line's product as read under the lock. The database keeps the same rules (apps/inventory/models.py), the last
    # guard; S3's are this service's alone, as the table can't read the product's row.
    # Rule 3 and S1: a Decimal with at most 3 places, below the column's top. PostgreSQL would round a 4th place itself,
    # the line alone and the total only after its adding, and the two would drift apart; a float is never exact. The
    # document rounds first, with the shared function (ADR-0024).
    if not _a_quantity(line.quantity):
        raise ValidationError(
            "A stock quantity is an exact number with at most 3 places.", code="stock.quantity_invalid"
        )
    if line.quantity == 0:
        raise ValidationError("A stock line moves something.", code="stock.quantity_zero")
    # The sign follows the type: in, out, or either way.
    if type not in EITHER_WAY and (line.quantity > 0) != (type in STOCK_IN):
        raise ValidationError("This kind of stock line goes the other way.", code="stock.wrong_sign")
    # Whole shillings above 0, and below the column's top (as the table's rule).
    if line.unit_cost is not None and not (whole_above_zero(line.unit_cost) and line.unit_cost < MONEY_TOP):
        raise ValidationError("A stock line's buying price is a whole amount above 0.", code="stock.cost_invalid")
    # S3: a drug's line names its lot; a line of a product with no lots names none; and the lot is the product's own.
    if product.tracks_batches and line.batch is None:
        raise ValidationError(
            "A product with batches names the batch on every stock line.", code="stock.batch_required"
        )
    if not product.tracks_batches and line.batch is not None:
        raise ValidationError("A product without batches names no batch.", code="stock.batch_not_tracked")
    if line.batch is not None and line.batch.product_id != product.pk:
        raise ValidationError("The batch is another product's.", code="stock.batch_other_product")
