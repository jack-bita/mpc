"""apps/inventory/models.py — the stock tables (02 §7): batches now, the stock book and its totals next (STK-1).

A Batch is one lot of a product that tracks batches (drugs): its lot number, its expiry, who supplied it and what it
cost the shop per base unit. Two boxes of the same tick dip from two lots are two batches, so the shop knows which box
sold and which expires first (S3, STK-11).

Who may add a batch is the document's that brings it (a delivery, STK-3; the opening count, STK-7), asked before it
calls find_or_add_batch (apps/inventory/services.py); the rules here are the ones the table keeps whoever writes, the
last guard (03 §5.6).
"""

from collections.abc import Collection

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Floor, Upper

from apps.catalog.models import MONEY_TOP, Product, whole_above_zero
from apps.core.models import Editable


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
