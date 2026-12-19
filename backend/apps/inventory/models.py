"""apps/inventory/models.py — the stock tables (02 §7): batches, the stock book and its totals (STK-1).

A Batch is one lot of a product that tracks batches (drugs): its lot number, its expiry, who supplied it and what it
cost the shop per base unit. Two boxes of the same tick dip from two lots are two batches, so the shop knows which box
sold and which expires first (S3, STK-11).

A StockMovement is one line of the stock book: what came into or left one place, in the product's base unit, and why
(S2). The book is the truth: its lines are never changed or deleted (T2), and a wrong one is fixed by a new line, a
reversal, that points at it (S4). E1's pumba: +1,000 kg opening, −150 sold as 3 bags, −12.5 sold loose, +500 delivered,
−2 spilled.

A StockBalance is the running total beside the book, one row per place × product × batch: 1,335.5 kg of pumba on
Vyakula's shelf. It saves adding up the whole book on every search, and it always equals the book's sum (S1): it is
changed only with a line, in the same transaction: its row made at 0 if it is new, then the line's quantity added by
PostgreSQL itself, never read first (post_movements).

Who may post is the document's that posts (a sale, a delivery, a loss, a count), asked before it calls the services in
apps/inventory/services.py; the rules here are the ones the tables keep whoever writes, the last guard (03 §5.6).
"""

from collections.abc import Collection

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Floor, Upper

from apps.catalog.models import MONEY_TOP, QUANTITY_TOP, Product, whole_above_zero
from apps.core.models import AppendOnly, Editable, ShopScoped
from apps.core.type_codes import TYPE_CODE_MAX_LENGTH, TYPE_CODE_SHAPE
from apps.shops.models import StockLocation


class Batch(Editable):
    # One lot of a batch-tracked product (02 §7): Dawa ya kuogesha, lot LT-2026-07, expires 30 Jun 2027. Editable,
    # built on ShopScoped (CORE-2): `id`, `shop`, who added it and when, and the `version` that keeps two people's edits
    # apart, as a mistyped expiry will be fixed one day. The edit history's trigger in this table's migration keeps
    # every old value (ADR-0036). Never deleted (rule 7): stock lines name it.

    # Whose lot. PROTECT: nothing is deleted. Kept as first written (the trigger in the migration): a batch moved to
    # another product would carry the first one's stock with it. No index of its own: the lot's rule below leads with
    # (shop, product), and answers "this product's batches" too.
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    # The lot printed on the box. blank=True: an empty one is still refused, by clean() with our own code
    # (batch.lot_blank) and by the database's rule below, as a product's name is (CAT-1).
    lot_number = models.CharField(max_length=40, blank=True)
    # The day it expires. Empty: nobody could read it, which is "unknown", never a guess; STK-3 flags such a lot.
    expiry_date = models.DateField(null=True, blank=True)
    # Who sold the lot to the shop, as typed. Text until contacts come (CONTACT-1), which may link it to a supplier.
    supplier = models.CharField(max_length=100, blank=True)
    # What the lot cost the shop, per base unit (02 §7): a drug's profit uses its batch's own cost (D11). Money,
    # numeric(14,2) and a Decimal (rule 3), in whole shillings above 0, as a product's buying price (CAT-2). Empty:
    # unknown. Only the first delivery's: a later delivery of the same lot keeps its own cost on its own lines (STK-3).
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    # When the shop first received it, as the document that brought it says (a delivery's arrival, STK-3).
    first_received_at = models.DateTimeField()

    class Meta(Editable.Meta):
        # Built on Editable.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2). full_clean
        # checks the same rules first, so a person gets a code, not a database error (ADR-0032).
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(lot_number=""),
                name="inventory_batch_lot_not_blank",
                violation_error_code="batch.lot_blank",
            ),
            # Whole shillings above 0, or unknown. Below MONEY_TOP, which a number that isn't one (NaN) never is, as on
            # a product's buying price.
            models.CheckConstraint(
                condition=models.Q(unit_cost__isnull=True)
                | models.Q(unit_cost__gt=0, unit_cost__lt=MONEY_TOP, unit_cost=Floor("unit_cost")),
                name="inventory_batch_cost_whole_above_zero",
                violation_error_code="batch.cost_invalid",
            ),
            # One row per product, lot and expiry (02 §7): two would split one lot's stock in two. The lot compared in
            # capitals (Upper), so "lt-2026-07" is "LT-2026-07"; an unknown expiry counts as one value
            # (nulls_distinct=False), which PostgreSQL otherwise never does, so a lot nobody could read the date of is
            # one batch too. Leads with `shop`, as every index does; find_or_add_batch's lookup reads it.
            models.UniqueConstraint(
                models.F("shop"),
                models.F("product"),
                Upper("lot_number"),
                models.F("expiry_date"),
                nulls_distinct=False,
                name="inventory_batch_lot_unique",
                violation_error_code="batch.taken",
                violation_error_message="This product has this lot with this expiry already.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.lot_number} ({self.expiry_date or 'expiry unknown'})"

    def clean_fields(self, exclude: Collection[str] | None = None) -> None:
        # full_clean runs this first: the lot and the supplier are trimmed before their lengths are checked, so the
        # spaces a person typed around a lot never make it two lots.
        self.lot_number = (self.lot_number or "").strip()
        self.supplier = (self.supplier or "").strip()
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        # Beside their boxes, each with its code, so the rules in Meta are skipped: one code, not two (as a product's
        # name and a buying price, CAT-1 and CAT-2).
        super().clean()
        errors: dict[str, ValidationError] = {}
        if not self.lot_number:
            errors["lot_number"] = ValidationError("A batch needs its lot number.", code="batch.lot_blank")
        if self.unit_cost is not None and not whole_above_zero(self.unit_cost):
            errors["unit_cost"] = ValidationError(
                "A batch's buying price is a whole amount above 0.", code="batch.cost_invalid"
            )
        if errors:
            raise ValidationError(errors)


class MovementType(models.TextChoices):
    # Why stock moved (02 §7): R1's seven. R2's (transfers, production, exchanges) and Later's (supplier returns) come
    # with their cards, with a migration that widens the rule below, so nothing can post one by mistake before then.
    OPENING = "opening", "Opening count"
    RECEIPT = "receipt", "Delivery received"
    SALE = "sale", "Sale"
    SALE_RETURN = "sale_return", "Sale return"
    LOSS = "loss", "Loss"
    COUNT_ADJUSTMENT = "count_adjustment", "Count adjustment"
    REVERSAL = "reversal", "Reversal"


# The sign each type's quantity takes (02 §7): stock in, stock out, or either. A count finds more or less than the book
# says; a reversal is the opposite of the line it fixes, whichever that was.
STOCK_IN = (MovementType.OPENING, MovementType.RECEIPT, MovementType.SALE_RETURN)
STOCK_OUT = (MovementType.SALE, MovementType.LOSS)
EITHER_WAY = (MovementType.COUNT_ADJUSTMENT, MovementType.REVERSAL)
# S4: the types a person decides, not a document's goods: each says why, and who.
NEEDS_A_REASON = (MovementType.LOSS, MovementType.COUNT_ADJUSTMENT, MovementType.REVERSAL)
# How long a reason may be: an audit line's length, a few sentences on a phone (post_movements checks it first).
REASON_MAX_LENGTH = 500


class StockMovement(AppendOnly):
    # One line of the stock book (02 §7). AppendOnly, built on ShopScoped (CORE-3): `id`, `shop`, `created_at`, and
    # `created_by`, who recorded it (02's `recorded_by`; empty for the system), as a setting's `created_by` says who set
    # it (CORE-4). Never changed or deleted, in PostgreSQL itself (the trigger in its migration, T2).

    # Where the stock moved: R1 has one place per side (D2), so this says which side's shelf. PROTECT: nothing is
    # deleted. No index of its own: the index below leads with `shop`.
    location = models.ForeignKey(StockLocation, on_delete=models.PROTECT, related_name="+", db_index=False)
    # What moved. related_name: the product's own way to its lines, `product.stock_movements`, which change_product
    # reads to keep `tracks_batches` once stock has moved (STK-1): catalog is a layer below and may not import this app,
    # and a link back names no module of ours (03 §5.1).
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stock_movements", db_index=False)
    # Which lot, for a product that tracks batches; empty for one that doesn't (S3). post_movements checks which; the
    # database can't, as it would read the product's row.
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False)
    # How much, in the product's base unit (S2), signed: + in, − out. numeric(14,3) and a Decimal (rule 3): 12.5 kg
    # sold loose is −12.500. Never 0, as a line that moves nothing says nothing.
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    type = models.CharField(max_length=20, choices=MovementType)
    # What one base unit cost the shop, copied onto the line (T4) by the document that posts it: a sale copies the
    # latest buying price, or a drug's batch's own (D11, SALE-2). Whole shillings above 0, as the prices it is copied
    # from; empty: unknown, never a guess.
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    # When it happened, which may be before it was recorded: a delivery completed next morning is dated at its arrival
    # (02 §7), and an offline sale at its sale.
    occurred_at = models.DateTimeField()
    # The document it came from: its table's code (apps/core/links.py) and its id, as an audit line's subject. No
    # foreign key can point at rows of many tables (a sale, a delivery, a count), so the database checks the code's
    # shape only, and the document's own card links it.
    source_type = models.CharField(max_length=TYPE_CODE_MAX_LENGTH)
    source_id = models.UUIDField()
    # Why, for a loss, an adjustment and a reversal (S4): "mfuko ulipasuka". Empty for the others, whose document says
    # why. As long as an audit line's reason.
    reason = models.CharField(max_length=REASON_MAX_LENGTH, blank=True)
    # The line a reversal fixes; empty for every other type. PROTECT: nothing is deleted. related_name="+": a line's
    # reversal is found by the unique rule below, never through the line.
    reverses = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )

    class Meta(AppendOnly.Meta):
        # Built on AppendOnly.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2). The database
        # is the last guard (03 §5.6); post_movements checks the same rules first.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(type__in=MovementType.values),
                name="inventory_stockmovement_type_known",
                violation_error_code="stock.type_unknown",
            ),
            # Never 0, and below the column's top either way, which only NaN reaches (as on a selling unit's size).
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0, quantity__lt=QUANTITY_TOP)
                | models.Q(quantity__lt=0, quantity__gt=-QUANTITY_TOP),
                name="inventory_stockmovement_quantity_not_zero",
                violation_error_code="stock.quantity_zero",
            ),
            # The sign follows the type: a sale never adds stock, a delivery never takes it away.
            models.CheckConstraint(
                condition=models.Q(type__in=STOCK_IN, quantity__gt=0)
                | models.Q(type__in=STOCK_OUT, quantity__lt=0)
                | models.Q(type__in=EITHER_WAY),
                name="inventory_stockmovement_sign_follows_type",
                violation_error_code="stock.wrong_sign",
            ),
            # A reversal names the line it fixes, and only a reversal names one. That its quantity is the line's
            # opposite, and that the line is no reversal itself, only reverse_movement checks: the table can't read the
            # other row.
            models.CheckConstraint(
                condition=models.Q(type=MovementType.REVERSAL, reverses__isnull=False)
                | (~models.Q(type=MovementType.REVERSAL) & models.Q(reverses__isnull=True)),
                name="inventory_stockmovement_reversal_names_its_line",
                violation_error_code="stock.reversal_unlinked",
            ),
            # S4: a loss, an adjustment and a reversal say why and who. post_movements trims the reason first, so
            # spaces alone are refused too.
            models.CheckConstraint(
                condition=~models.Q(type__in=NEEDS_A_REASON)
                | (~models.Q(reason="") & models.Q(created_by__isnull=False)),
                name="inventory_stockmovement_reason_and_name",
                violation_error_code="stock.reason_required",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__isnull=True)
                | models.Q(unit_cost__gt=0, unit_cost__lt=MONEY_TOP, unit_cost=Floor("unit_cost")),
                name="inventory_stockmovement_cost_whole_above_zero",
                violation_error_code="stock.cost_invalid",
            ),
            # The list of codes lives in code, where the database can't see it, but a code's shape it can check.
            models.CheckConstraint(
                condition=models.Q(source_type__regex=TYPE_CODE_SHAPE),
                name="inventory_stockmovement_source_type_shape",
                violation_error_code="stock.source_type_invalid",
            ),
            # A line is fixed once at most (T2): two reversals of one sale would put its stock back twice. A reversal
            # is never itself reversed: reverse_movement refuses it, and the right line is posted again instead.
            models.UniqueConstraint(
                fields=["shop", "reverses"],
                name="inventory_stockmovement_reversed_once",
                violation_error_code="stock.reversed_already",
            ),
        ]
        indexes = [
            # One place's product and batch, the total's own key: its lines, to add them up (STK-9's nightly check), and
            # whether a product has any line at all (change_product, STK-1). Leads with `shop` (03 §9).
            models.Index(fields=["shop", "product", "location", "batch"], name="inventory_stockmovement_key"),
        ]

    def __str__(self) -> str:
        return f"{self.type} {self.quantity}"


class StockBalance(ShopScoped):
    # The running total of one place × product × batch (02 §7): the sum of its lines in the book (S1). ShopScoped:
    # `id`, `shop`, `created_at` and `created_by` (always empty: only the system's posting writes it). Not a ledger,
    # as each line changes it, and not an office record either: nobody edits it, so it keeps no edit history
    # (NO_EDIT_HISTORY, backend/tests/sweep_lists.py), the book being its history. Never deleted (the trigger in its
    # migration): a total that reaches 0 stays at 0, and a nightly rebuild (STK-9) corrects one in place.

    location = models.ForeignKey(StockLocation, on_delete=models.PROTECT, related_name="+", db_index=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False)
    # The total, in the product's base unit (S2). Below 0 too: the stock number never blocks a real sale (D10); the
    # warning and the flag come with SALE-2 and STK-9.
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=0)

    class Meta(ShopScoped.Meta):
        constraints = [
            # One total per place, product and batch: the key the atomic increment finds its row by, and the conflict
            # its insert waits on when two first lines of a product arrive at once (post_movements). No batch counts
            # as one value (nulls_distinct=False), so pumba has one total per shelf, not one per line. Leads with
            # `shop`.
            models.UniqueConstraint(
                fields=["shop", "location", "product", "batch"],
                nulls_distinct=False,
                name="inventory_stockbalance_one_per_key",
                violation_error_code="stock_balance.taken",
            ),
        ]

    def __str__(self) -> str:
        return str(self.quantity)
