"""apps/catalog/services.py — every write to the catalog's tables, one function per action (03 §5).

write_units puts the four units back (CAT-1). The migration writes them once on every new database; the demo seed's
wipe empties every table each morning, units too, so the seed calls this after it (DATA-1).

The product's actions (CAT-1): add_product, change_product, archive_product and bring_back_product; and a side's own
row, put_on_side and change_product_side. Who may is one rule, 02 §6 (Jack, CAT-1: B): `product.manage` on the
product's sides, never on the whole shop.

    the action                                       the key on
    add a product                                    every side it starts on
    change it, archive it, bring it back             every side it is sold on
    put it on a new side                             the new side
    change one side's row (shelf, reorder, sold?)    that side

A change to the product itself reaches every side it is sold on, so the Order writer on Vyakula alone may change a
Vyakula product, and not the mineral lick both sides sell. `by=None` is the system or the superuser, as the demo seed
sets a shop up: nobody's key is asked. Every action saves inside recording_changes and names each row, so the laptops'
copy (CAT-6) gets every change from the first one.

Locks: each action on a product, or on one of its sides' rows, locks the product's row first (FOR NO KEY UPDATE, as
editing() does), and only then reads its sides. So the sides a change was checked on are the sides it lands on: a side
put on, or taken off, while someone renames the product waits for the rename, or the rename waits for it. Always the
product's row first, then a side's row, never the other way round, so two actions never wait for each other.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import ValidationError

from apps.catalog.models import Product, ProductSide, ProductStatus, Unit, UnitCode
from apps.control.models import AuditAction
from apps.control.services import audit
from apps.core.changes import record_change, recording_changes
from apps.core.editing import editing
from apps.core.models import ChangeOp
from apps.core.permissions import Permission
from apps.core.tenancy import ShopMismatch
from apps.people.models import StaffMember
from apps.people.permissions import require
from apps.shops.models import Shop, Side


def write_units() -> None:
    """Make sure the four units are there: the missing ones are written, the ones there are left as they are. One
    INSERT … ON CONFLICT DO NOTHING (`ignore_conflicts`), so running it twice changes nothing, and nothing is read
    first that another start could change in between.

    A test marked `django_db(transaction=True)` runs after tests that empty every table, units included (pytest-django
    runs those last, and Django empties the tables after each one): one that needs a unit calls this first."""
    Unit.objects.bulk_create([Unit(code=code) for code in UnitCode.values], ignore_conflicts=True)


@dataclass(frozen=True)
class StartingSide:
    """A side a new product starts on, with what is that side's own: its shelf label, and when to buy more (in the
    product's base unit; None: no reminder)."""

    side: Side
    shelf_label: str = ""
    reorder_level: Decimal | None = None
    reorder_qty: Decimal | None = None


def add_product(
    shop: Shop,
    *,
    product_id: uuid.UUID,
    name: str,
    base_unit: str,
    sides: Sequence[StartingSide],
    by: StaffMember | None,
    other_names: Sequence[str] = (),
    barcodes: Sequence[str] = (),
    tracks_batches: bool = False,
    prescription_only: bool = False,
) -> Product:
    """Add a product to the shop's list, on the sides it starts on (02 §6): Pumba, in kg, on Vyakula. `product_id`: the
    client's (ADR-0007), so a form sent twice makes one product (CreateOnceMixin, CAT-4). `base_unit`: the unit's code,
    "kg". `by`: who adds it, with product.manage on every side it starts on; None for the system or the superuser.
    Refuses no side at all (product.side_required); and what the tables refuse, each beside its box: no name
    (product.name_blank), a name an active product has (product.name_taken), a unit not of the four, a side twice
    (product_side.taken), a reorder level below 0 or an amount of 0. Returns the product as saved."""
    # T1: a person or a side of another shop is a bug in the calling code, never a person's mistake: the route finds
    # them in the one shop open. A server error, before anything is read.
    if by is not None and by.shop_id != shop.pk:
        raise ShopMismatch("add_product was given a person of another shop.")
    if any(start.side.shop_id != shop.pk for start in sides):
        raise ShopMismatch("add_product was given a side of another shop.")
    # A product on no side is sold nowhere, and "every side it is sold on" would ask nobody's key: refused, beside the
    # sides' boxes.
    if not sides:
        raise ValidationError(
            {"sides": ValidationError("A product starts on one side at least.", code="product.side_required")}
        )
    with recording_changes(shop):
        # First, so someone without the key on one of the sides writes nothing; read afresh, so a key taken away a
        # moment ago counts.
        for start in sides:
            _require_on(by, start.side)
        product = Product(
            id=product_id,
            shop=shop,
            name=name,
            other_names=list(other_names),
            base_unit_id=base_unit,
            barcodes=list(barcodes),
            tracks_batches=tracks_batches,
            prescription_only=prescription_only,
            created_by=by,
        )
        # The table's checks first, so a person gets a code beside the box, not a database error (ADR-0032); it trims
        # the name and tidies the lists. An INSERT, never an UPDATE: an id another row holds clashes, loudly (03 §5.4).
        product.full_clean()
        product.save(force_insert=True)
        record_change(product)
        for start in sides:
            row = ProductSide(
                shop=shop,
                product=product,
                side=start.side,
                shelf_label=start.shelf_label,
                reorder_level=start.reorder_level,
                reorder_qty=start.reorder_qty,
                created_by=by,
            )
            # A side named twice meets the first's row here (product_side.taken), and the whole product goes back.
            row.full_clean()
            row.save(force_insert=True)
            record_change(row)
    return product


def change_product(
    product: Product,
    *,
    version: int,
    name: str,
    other_names: Sequence[str],
    base_unit: str,
    barcodes: Sequence[str],
    tracks_batches: bool,
    prescription_only: bool,
    by: StaffMember | None,
) -> Product:
    """Change a product's own fields, all of them as the form sends them, unless someone else changed it since
    `version` was read (02 §1). `by`: who changes it, with product.manage on every side it is sold on (Jack, CAT-1: B);
    None for the system or the superuser. Refuses an archived product (product.archived), and what add_product's
    tables refuse. The unit and the batches change freely until the stock moves: STK-1 freezes them (S2, S3). Returns
    the product as saved."""
    with recording_changes(product.shop_id):
        # editing() checks who acts belongs to the shop (T1), locks the product's row, refuses a stale version, and
        # after the block checks the row (full_clean) and saves it with the next version.
        with editing(product, version=version, by=by) as fresh:
            _check_active(fresh)
            _require_on_every_side(by, fresh)
            fresh.name = name
            fresh.other_names = list(other_names)
            fresh.base_unit_id = base_unit
            fresh.barcodes = list(barcodes)
            fresh.tracks_batches = tracks_batches
            fresh.prescription_only = prescription_only
        # After editing() ends, at the block's own level, never inside it: that part could roll back alone, and leave a
        # line for a change never saved (apps/core/changes.py).
        record_change(fresh)
    return fresh


def archive_product(product: Product, *, version: int, reason: str, by: StaffMember | None) -> Product:
    """Take a product out of the lists and every side's counter (02 §6): "Haiuzwi tena". Never deleted (rule 7): its
    row stays, a sale's line or a count may name it, and it can be brought back. `by`: who archives it, with
    product.manage on every side it is sold on, as it vanishes from each; None for the system or the superuser. Who,
    when and why go in the audit trail (02 §13). Refuses no reason (product.reason_required), one archived already
    (product.archived) and a stale version. Returns the product as saved."""
    return _set_status(
        product,
        version=version,
        reason=reason,
        by=by,
        to=ProductStatus.ARCHIVED,
        action=AuditAction.PRODUCT_ARCHIVE,
        # The laptops drop it at their next pull (SYNC-1).
        op=ChangeOp.ARCHIVE,
    )


def bring_back_product(product: Product, *, version: int, reason: str, by: StaffMember | None) -> Product:
    """Put an archived product back in the lists, on the sides it was sold on when archived (02 §6). `by`: who brings
    it back, with product.manage on every one of those sides; None for the system or the superuser. Who, when and why
    go in the audit trail. Refuses no reason (product.reason_required), one not archived (product.not_archived), a
    name an active product took since (product.name_taken), and a stale version. Returns the product as saved."""
    return _set_status(
        product,
        version=version,
        reason=reason,
        by=by,
        to=ProductStatus.ACTIVE,
        action=AuditAction.PRODUCT_BRING_BACK,
        op=ChangeOp.UPSERT,
    )


def put_on_side(
    product: Product,
    side: Side,
    *,
    by: StaffMember | None,
    shelf_label: str = "",
    reorder_level: Decimal | None = None,
    reorder_qty: Decimal | None = None,
) -> ProductSide:
    """Put a product on one more side (02 §6): Dawa's dewormer on Vyakula too. `by`: who puts it there, with
    product.manage on that side alone, as it changes what that side sells and nothing on the others; None for the
    system or the superuser. Refuses an archived product (product.archived), a side it is on already, even switched off
    (product_side.taken: switch that row on with change_product_side), and a reorder level below 0 or an amount of 0.
    Returns the new row as saved."""
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("put_on_side was given a person of another shop.")
    if side.shop_id != product.shop_id:
        raise ShopMismatch("put_on_side was given a side of another shop.")
    with recording_changes(product.shop_id):
        fresh = _lock(product.pk)
        _check_active(fresh)
        _require_on(by, side)
        row = ProductSide(
            shop_id=fresh.shop_id,
            product=fresh,
            side=side,
            shelf_label=shelf_label,
            reorder_level=reorder_level,
            reorder_qty=reorder_qty,
            created_by=by,
        )
        row.full_clean()
        row.save(force_insert=True)
        record_change(row)
    return row


def change_product_side(
    row: ProductSide,
    *,
    version: int,
    sold_here: bool,
    shelf_label: str,
    reorder_level: Decimal | None,
    reorder_qty: Decimal | None,
    by: StaffMember | None,
) -> ProductSide:
    """Change a product's row on one side, all of it as the form sends it, unless someone else changed it since
    `version` was read (02 §1): its shelf label, when to buy more, and whether the side sells it. `by`: who changes it,
    with product.manage on that side alone; None for the system or the superuser. Refuses an archived product
    (product.archived), taking it off its last side (product.last_side: archive it instead), a reorder level below 0 or
    an amount of 0, and a stale version. Returns the row as saved."""
    with recording_changes(row.shop_id):
        # The product's row first, then this one (editing() locks it): the order every action here keeps.
        product = _lock(row.product_id)
        _check_active(product)
        with editing(row, version=version, by=by) as fresh:
            _require_on(by, fresh.side)
            if fresh.sold_here and not sold_here:
                # Off its last side, a product is sold nowhere, and "every side it is sold on" would ask nobody's key.
                others = ProductSide.objects.filter(product_id=fresh.product_id, sold_here=True).exclude(pk=fresh.pk)
                if not others.exists():
                    raise ValidationError(
                        {
                            "sold_here": ValidationError(
                                "A product is sold on one side at least. Archive it instead.", code="product.last_side"
                            )
                        }
                    )
            fresh.sold_here = sold_here
            fresh.shelf_label = shelf_label
            fresh.reorder_level = reorder_level
            fresh.reorder_qty = reorder_qty
        record_change(fresh)
    return fresh


def _set_status(
    product: Product,
    *,
    version: int,
    reason: str,
    by: StaffMember | None,
    to: ProductStatus,
    action: AuditAction,
    op: ChangeOp,
) -> Product:
    # Archive and bring back are one change each way: the status, its audit line with who and why, and its change line.
    # T3: always why. Checked before anything is locked, beside the reason's box; audit() keeps it, trimmed.
    if not reason.strip():
        raise ValidationError({"reason": ValidationError("A reason is required.", code="product.reason_required")})
    was = ProductStatus.ACTIVE if to == ProductStatus.ARCHIVED else ProductStatus.ARCHIVED
    with recording_changes(product.shop_id):
        with editing(product, version=version, by=by) as fresh:
            if fresh.status != was:
                # An archived product archived again, or an active one brought back: a line for nothing.
                code = "product.archived" if was == ProductStatus.ACTIVE else "product.not_archived"
                raise ValidationError(f"The product is not {was}.", code=code)
            # Asked on the sides it is sold on now: an archived product keeps its rows as they were, so bringing it
            # back asks the same sides archiving did.
            _require_on_every_side(by, fresh)
            # The status changes only here, and full_clean, after the block, checks the name is free again
            # (product.name_taken), as archiving freed it for another.
            fresh.status = to
        # Inside the block's transaction, after the save, as audit() asks: the change and its line together or not at
        # all.
        audit(action=action, subject=fresh, reason=reason, by=by, before={"status": was}, after={"status": to})
        record_change(fresh, op)
    return fresh


def _lock(product_id: uuid.UUID) -> Product:
    # The product's row, read again and locked until the transaction ends (FOR NO KEY UPDATE, as editing() locks): the
    # first step of every action on a side's row, so the sides a change was checked on stay the sides it lands on.
    return Product.objects.select_for_update(no_key=True).get(pk=product_id)


def _check_active(product: Product) -> None:
    # An archived product is out of the lists: a change would reach no screen, and come back as a surprise when it is
    # brought back. Bring it back first.
    if product.status == ProductStatus.ARCHIVED:
        raise ValidationError("The product is archived. Bring it back first.", code="product.archived")


def _require_on(by: StaffMember | None, side: Side) -> None:
    # product.manage on one side; nothing asked of the system or the superuser (by=None).
    if by is not None:
        require(by, Permission.PRODUCT_MANAGE, side)


def _require_on_every_side(by: StaffMember | None, product: Product) -> None:
    # Jack's B (02 §6): product.manage on every side the product is sold on. A product is sold on one side at least
    # (add_product, change_product_side), so this always asks someone's key. The caller holds the product's lock, so no
    # side is put on or taken off while it asks.
    if by is None:
        return
    sides = Side.objects.filter(
        pk__in=ProductSide.objects.filter(product_id=product.pk, sold_here=True).values("side_id")
    ).order_by("pk")
    for side in sides:
        require(by, Permission.PRODUCT_MANAGE, side)
