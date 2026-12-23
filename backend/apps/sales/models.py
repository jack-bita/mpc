"""apps/sales/models.py — the sale's tables (02 §9): a sale, its lines, and the money that paid it (SALE-2).

A Sale is one purchase on one side (ADR-0003), made at a laptop and kept by the server as the laptop sent it. The shop's
story (E2, paid in full): a bag of pumba agreed at 61,000 and 0.35 kg loose at 1,310, paid in cash:

    Sale        V1-0012 · side V · completed · step 1 · list 65,490 − discount 4,031 = total 61,459 · paid 61,459
      SaleLine  1 × Mfuko 50 kg (50 kg)    list 65,000 · floor 60,000 · agreed 61,000 → 61,000 (4,000 off)
      SaleLine  0.35 × Kilo (0.35 kg)      list 1,400  · no floor     · agreed 1,310  →    459 (31 off)
    PaymentAllocation   the 61,459 cash payment → this sale, 61,459

Each line copies the values it was sold with (T4): the price list, the floor, the size, and the buying price the server
fills in (ADR-0011), so a new price never changes a sale made before it. A sale copies its rounding step too, so its
sums can be worked out again years later (SALE-1's calculations, whatever the setting says then).

Lines and allocations are ledgers (rule 2): written once, never changed or deleted, by AppendOnly in Python and the
trigger in this app's migration in PostgreSQL (ADR-0021). The sale itself is a document, not a ledger: its status will
move (SALE-11 cancels one), so it keeps the history of its edits instead (ADR-0036), and is never deleted (rule 7).

Written only by post_sale (apps/sales/services.py). The rules here are the ones the tables keep whoever writes, the last
guard (03 §5.6).
"""

from django.db import models
from django.db.models.functions import Floor

from apps.catalog.models import MONEY_TOP, QUANTITY_TOP, Product, SellingUnit
from apps.control.facts import FlagFacts
from apps.core.models import AppendOnly, CounterRecord
from apps.inventory.models import Batch
from apps.money.models import Payment
from apps.people.models import StaffMember
from apps.shops.models import Side


class SaleStatus(models.TextChoices):
    # 02 §14's life of a sale, as the server sees it. No draft: a draft stays on the laptop, and the server first sees a
    # sale once it is sent to the cashier or confirmed. A one-screen sale handed over at once is completed in one tap;
    # SALE-2 keeps only those. The other three come with the cards that make them (collect later, the Foods cashier,
    # SALE-11's cancel), but the list is whole now, so their migration changes no rule.
    AWAITING_PAYMENT = "awaiting_payment", "Awaiting payment"
    CONFIRMED = "confirmed", "Confirmed"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class PriceTier(models.TextChoices):
    # Which list a sale's prices were copied from (02 §9): retail for a walk-in customer, jumla for a wholesale one.
    # Switching a sale to jumla is SALE-10's; until then every sale is retail.
    RETAIL = "retail", "Retail"
    JUMLA = "jumla", "Jumla"


def _whole(field: str, *, above_zero: bool = False) -> models.Q:
    # Whole shillings (Jack, 16 Nov 2026), below the column's top, which only NaN reaches: 0 and above, or above 0.
    lowest = {f"{field}__gt": 0} if above_zero else {f"{field}__gte": 0}
    return models.Q(**lowest, **{f"{field}__lt": MONEY_TOP, field: Floor(field)})


class Sale(CounterRecord):
    # A CounterRecord (SYNC-4): the laptop that made it, its number there, the laptop's clock and the server's at
    # arrival. `created_by` is who wrote it at the counter (02's `written_by`, X3).

    # The side it was sold on: one sale, one side (ADR-0003), its stock and its money that side's. PROTECT: nothing is
    # deleted. No index of its own: indexes lead with `shop`.
    side = models.ForeignKey(Side, on_delete=models.PROTECT, related_name="+", db_index=False)
    # The receipt's number, as the laptop printed it: "V1-0012", its code and its own count. Not unique (Jack, SALE-2:
    # A): a laptop wiped and counting again from 1 prints a number twice, and both sales are kept, as the money changed
    # hands; a refusal would come back at every push. SALE-4 keeps a laptop's count from going back.
    number = models.CharField(max_length=20)
    status = models.CharField(max_length=20, choices=SaleStatus)
    price_tier = models.CharField(max_length=10, choices=PriceTier, default=PriceTier.RETAIL)
    # The shop's rounding step the sale was worked out with (money.rounding_step), copied (T4): its lines are rounded
    # to it, so the same sums come again with it, whatever the setting says later.
    rounding_step = models.DecimalField(max_digits=14, decimal_places=2)
    # Its totals, stored for speed, always worked out again from its lines and allocations (02 §9, sale_totals):
    # list − discount = total, and paid + credit = total. The discount may be below 0 when a line sold above its list.
    list_total = models.DecimalField(max_digits=14, decimal_places=2)
    discount_total = models.DecimalField(max_digits=14, decimal_places=2)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    paid = models.DecimalField(max_digits=14, decimal_places=2)
    credit = models.DecimalField(max_digits=14, decimal_places=2)
    # When it happened in the shop, and the shop's day it belongs to (02 §1): the day's drawer and report read it.
    occurred_at = models.DateTimeField()
    business_date = models.DateField()
    # Who confirmed it (took the payment) and who handed the goods over, each with its time. One person and one moment
    # on a one-screen sale; two on the Foods side (R2). Empty while a sale waits for its cashier or its collection.
    confirmed_by = models.ForeignKey(
        StaffMember, on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    handed_over_by = models.ForeignKey(
        StaffMember, on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
    handed_over_at = models.DateTimeField(null=True, blank=True)

    class Meta(CounterRecord.Meta):
        # Built on CounterRecord.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2).
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=SaleStatus.values),
                name="sales_sale_status_known",
                violation_error_code="sale.status_unknown",
            ),
            models.CheckConstraint(
                condition=models.Q(price_tier__in=PriceTier.values),
                name="sales_sale_price_tier_known",
                violation_error_code="sale.price_tier_unknown",
            ),
            # A receipt has a number; a sale printed with none couldn't be found again.
            models.CheckConstraint(
                condition=models.Q(number__regex=r"\S"),
                name="sales_sale_number_given",
                violation_error_code="sale.number_missing",
            ),
            models.CheckConstraint(
                condition=_whole("rounding_step", above_zero=True),
                name="sales_sale_step_whole_above_zero",
                violation_error_code="sale.step_invalid",
            ),
            # Each total whole and from 0; the discount alone may be below 0 (SALE-1), so it has only the column's top.
            models.CheckConstraint(
                condition=_whole("list_total") & _whole("total") & _whole("paid") & _whole("credit"),
                name="sales_sale_totals_whole",
                violation_error_code="sale.totals_invalid",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_total=Floor("discount_total")),
                name="sales_sale_discount_whole",
                violation_error_code="sale.totals_invalid",
            ),
            # 02 §15: the three numbers of SALE-1 always agree, and the money too.
            models.CheckConstraint(
                condition=models.Q(total=models.F("list_total") - models.F("discount_total")),
                name="sales_sale_list_minus_discount_is_total",
                violation_error_code="sale.totals_invalid",
            ),
            models.CheckConstraint(
                condition=models.Q(total=models.F("paid") + models.F("credit")),
                name="sales_sale_paid_and_credit_make_the_total",
                violation_error_code="sale.totals_invalid",
            ),
            # Confirmed and handed over say who and when, both or neither.
            models.CheckConstraint(
                condition=models.Q(confirmed_by__isnull=True, confirmed_at__isnull=True)
                | models.Q(confirmed_by__isnull=False, confirmed_at__isnull=False),
                name="sales_sale_confirmed_whole",
            ),
            models.CheckConstraint(
                condition=models.Q(handed_over_by__isnull=True, handed_over_at__isnull=True)
                | models.Q(handed_over_by__isnull=False, handed_over_at__isnull=False),
                name="sales_sale_handed_over_whole",
            ),
            # Who wrote it, always: a sale is made by a person at a counter (X3), never by the system.
            models.CheckConstraint(condition=models.Q(created_by__isnull=False), name="sales_sale_written_by_someone"),
        ]
        indexes = [
            # A receipt found by its number, the paper in the customer's hand. Not unique (above). Leads with `shop`.
            models.Index(fields=["shop", "number"], name="sales_sale_by_number"),
            # Mauzo reads a period's sales (SALE-17): the shop and the day find them, for a day's total as for a year's,
            # without passing over the sales of every other day. The time and the id after them put one day's sales in
            # the order its list shows them, so that list needs no index of its own.
            models.Index(fields=["shop", "business_date", "occurred_at", "id"], name="sales_sale_by_day"),
        ]

    def __str__(self) -> str:
        return f"{self.number} {self.total}"

    def flag_facts(self) -> FlagFacts:
        # What a flag about this sale says on its page (CTRL-4): its receipt's number, so the manager can find the
        # paper in the customer's hand (SALE-15's total_mismatch, and the catalog's flags after it).
        return FlagFacts(receipt=self.number)


class SaleLine(AppendOnly):
    # One line of a sale, written once with its sale and never changed (T4): the values it was sold with stay, so a new
    # price or a new buying price never rewrites what this customer paid, or what the shop earned.

    # Its sale. related_name: a sale's own way to its lines, `sale.lines`. No index of its own: the index below leads
    # with `shop`, then the sale.
    sale = models.ForeignKey(Sale, on_delete=models.PROTECT, related_name="lines", db_index=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    selling_unit = models.ForeignKey(SellingUnit, on_delete=models.PROTECT, related_name="+", db_index=False)
    # How many selling units: 1 bag, 0.35 kilo (weighed). Above 0.
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    # The unit's size when it was sold, in base units, copied (T4): a bag's 50 kg. A unit's size never changes (P1), but
    # the line holds its own copy, so it is read without the unit's row. base_qty = quantity × factor, what left the
    # stock (S2).
    factor = models.DecimalField(max_digits=14, decimal_places=3)
    base_qty = models.DecimalField(max_digits=14, decimal_places=3)
    # The prices it was sold with, copied as the laptop had them (02 §17: a price changed meanwhile doesn't matter):
    # the list price of the sale's tier, the floor (empty: no bargaining) and the price agreed.
    list_price = models.DecimalField(max_digits=14, decimal_places=2)
    floor_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    # Its sums, by line_sums (SALE-1): quantity × agreed price and quantity × list price, each rounded to the sale's
    # step, and the difference. The discount is below 0 when the line sold above its list (no rule asks it >= 0).
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    list_amount = models.DecimalField(max_digits=14, decimal_places=2)
    discount = models.DecimalField(max_digits=14, decimal_places=2)
    # What one base unit cost the shop, filled by the server at posting, never sent by a laptop (02 §9): the batch's
    # own for a drug lot with one (D11), else the latest buying price on the sale's day; empty: unknown (ADR-0011).
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    # The lot the laptop picked, for a product that tracks batches; empty for one that doesn't (S3). SALE-8 lets a line
    # take from more than one lot.
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False)

    class Meta(AppendOnly.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0, quantity__lt=QUANTITY_TOP),
                name="sales_saleline_quantity_above_zero",
                violation_error_code="sale.quantity_invalid",
            ),
            models.CheckConstraint(
                condition=models.Q(factor__gt=0, factor__lt=QUANTITY_TOP),
                name="sales_saleline_factor_above_zero",
                violation_error_code="sale.quantity_invalid",
            ),
            # S2: what left the stock is the quantity in its unit's size, exactly; post_sale refuses one with more
            # places than a quantity holds, never rounds it.
            models.CheckConstraint(
                condition=models.Q(base_qty=models.F("quantity") * models.F("factor")),
                name="sales_saleline_base_qty_is_quantity_times_factor",
                violation_error_code="sale.quantity_invalid",
            ),
            # Prices whole above 0 as the price list's are (CAT-2); the agreed one may be 0 (given away), never below.
            models.CheckConstraint(
                condition=_whole("list_price", above_zero=True)
                & (models.Q(floor_price__isnull=True) | _whole("floor_price", above_zero=True))
                & _whole("unit_price"),
                name="sales_saleline_prices_whole",
                violation_error_code="sale.price_invalid",
            ),
            models.CheckConstraint(
                condition=_whole("line_total")
                & _whole("list_amount")
                & models.Q(discount=Floor("discount"), discount__gt=-MONEY_TOP, discount__lt=MONEY_TOP),
                name="sales_saleline_sums_whole",
                violation_error_code="sale.price_invalid",
            ),
            # 02 §9 (v1.83): a line's list − discount is its total, in whole shillings.
            models.CheckConstraint(
                condition=models.Q(line_total=models.F("list_amount") - models.F("discount")),
                name="sales_saleline_line_list_minus_discount_is_total",
                violation_error_code="sale.price_invalid",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__isnull=True) | _whole("unit_cost", above_zero=True),
                name="sales_saleline_cost_whole_above_zero",
                violation_error_code="sale.cost_invalid",
            ),
            # X3: written at the counter by its seller, never by the system, as a payment is.
            models.CheckConstraint(
                condition=models.Q(created_by__isnull=False), name="sales_saleline_written_by_someone"
            ),
        ]
        indexes = [
            # A sale's lines, read with it. Leads with `shop` (03 §9).
            models.Index(fields=["shop", "sale"], name="sales_saleline_by_sale"),
        ]

    def __str__(self) -> str:
        return f"{self.quantity} × {self.unit_price}"


class PaymentAllocation(AppendOnly):
    # How much of a payment paid a sale (02 §9): a sale's `paid` is the sum of its allocations. A ledger (rule 2),
    # written once with its sale. A payment voided later pays nothing: SALE-11 makes void_payment undo its allocations.
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="+", db_index=False)
    sale = models.ForeignKey(Sale, on_delete=models.PROTECT, related_name="allocations", db_index=False)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta(AppendOnly.Meta):
        constraints = [
            models.CheckConstraint(
                condition=_whole("amount", above_zero=True),
                name="sales_paymentallocation_allocation_whole_above_zero",
                violation_error_code="sale.allocation_invalid",
            ),
            # X3: written with its sale, by its seller, as the payment it links is (money_payment_typed_by_someone).
            models.CheckConstraint(
                condition=models.Q(created_by__isnull=False), name="sales_paymentallocation_written_by_someone"
            ),
        ]
        indexes = [
            # A sale's money, and a payment's sales (B1 later: never more than the payment). Both lead with `shop`.
            models.Index(fields=["shop", "sale"], name="sales_allocation_by_sale"),
            models.Index(fields=["shop", "payment"], name="sales_allocation_by_payment"),
        ]

    def __str__(self) -> str:
        return f"{self.amount}"
