"""apps/money/models.py — the money tables (02 §10): today the payments a customer hands over (MONEY-1).

A Payment is money a customer gave the shop, kept as it landed: which side it was for, into which account, how much,
who took it and when. A customer buys two bottles of dawa ya kupe on the Dawa side for 12,000 and pays cash; Asha takes
it into side D's drawer at 10:14:

    Payment  side D · Droo D · cash · 12,000 · received by Asha · 10:14 · not voided

Money, so a ledger (rule 2, T2): written once, never changed or deleted. A wrong one is voided, once, with who, when and
why, and stays in the book struck through; the right one is a new row. AppendOnly (CORE-3) refuses a second save() and
any delete() in Python, and the trigger in this table's migration refuses the same in PostgreSQL, all but the void
stamp, filled once (ADR-0021).

Cash only for now. The other columns 02 §10 names come with the cards that need them: the drawer's day (CASH-1), mobile
money and bank with their transaction code and an offline duplicate (MONEY-3), the cash change of a payment too big
(MONEY-4), who paid (DEBT-1, DEBT-6), and an approval of a void (SALE-6 builds Approval).

Written only by take_cash_payment and void_payment (apps/money/services.py). Who may take or void one is the document's
question that calls them (a sale, SALE-2; a cancel, SALE-11); the rules here are the ones the table keeps whoever
writes, the last guard (03 §5.6).
"""

from django.db import models
from django.db.models.functions import Floor

from apps.catalog.models import MONEY_TOP
from apps.core.models import AppendOnly
from apps.shops.models import PaymentAccount, Side


class PaymentMethod(models.TextChoices):
    # How the money came (02 §10). Cash alone for now: MONEY-3 adds mobile money and bank, which need a transaction
    # code (M2), and SALE-13's exchange adds returned goods. A new method is a new choice and a new migration, as the
    # table's rule below lists the known ones.
    CASH = "cash", "Cash"


class Payment(AppendOnly):
    # One payment (02 §10). AppendOnly, built on ShopScoped (CORE-3): `id` (UUIDv7, sent by the laptop, so a retry
    # never makes two), `shop`, `created_at`, and `created_by`, who typed it, which may be another person than who took
    # the money (`received_by`, below).

    # Which side the money is for: each side keeps its own day and its own drawer (02 §4). PROTECT: nothing is deleted.
    # No index of its own: no read starts from the side alone, and the index below leads with `shop`.
    side = models.ForeignKey(Side, on_delete=models.PROTECT, related_name="+", db_index=False)
    # Where the money landed: today the side's cash drawer. That it is a drawer, active, and serves this side, the
    # service checks: the table can't read the account's row or its sides.
    account = models.ForeignKey(PaymentAccount, on_delete=models.PROTECT, related_name="+", db_index=False)
    method = models.CharField(max_length=20, choices=PaymentMethod)
    # What landed in the account. Money, so numeric(14,2) and a Decimal, never a float (rule 3, M1); whole shillings
    # above 0, as every amount the shop counts (Jack, 16 Nov 2026).
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    # Who took the money into their hands: the cashier whose drawer must hold it at the count (CASH-3). Never empty:
    # money nobody took can't be in a drawer.
    received_by = models.ForeignKey("people.StaffMember", on_delete=models.PROTECT, related_name="+", db_index=False)
    # When it was taken, a moment in UTC (03 §9): an offline sale's payment keeps its sale's time, not the time it
    # reached the server.
    received_at = models.DateTimeField()
    # The void stamp (03 §5.6): empty while the payment counts, filled once when it is voided, then frozen, as the
    # trigger makes PostgreSQL hold it. The same shape as an advance's. That whoever voids is of this row's shop is the
    # void service's check (T1): the database can't hold it with one column. The fourth part, `void_approval`, comes
    # with the Approval table (SALE-6), as an advance's table has none either.
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        "people.StaffMember", on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
    void_reason = models.TextField(blank=True)

    class Meta(AppendOnly.Meta):
        # Built on AppendOnly.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2). The service
        # checks the same rules first, so these only meet a bug in our own code (03 §5.6).
        constraints = [
            # The method is one we know: a payment of a kind no screen and no report reads would be lost money.
            models.CheckConstraint(
                condition=models.Q(method__in=PaymentMethod.values),
                name="money_payment_method_known",
                violation_error_code="payment.method_unknown",
            ),
            # Money was given, so it is more than nothing; whole shillings; and below the column's top, which only NaN
            # reaches (as a price's). FLOOR of a whole amount is itself. A payment below 0 would be money out of the
            # drawer, which is a refund (CASH-2), never a payment.
            models.CheckConstraint(
                condition=models.Q(amount__gt=0, amount__lt=MONEY_TOP, amount=Floor("amount")),
                name="money_payment_amount_whole_above_zero",
                violation_error_code="payment.amount_invalid",
            ),
            # Who typed it is part of the payment (the row's created_by), as who took the money is: a row with nobody's
            # name could never be asked about. ShopScoped leaves the column empty for what the system writes, and no
            # system job takes money. No code: take_cash_payment always names someone, so only a bug breaks it.
            models.CheckConstraint(condition=models.Q(created_by__isnull=False), name="money_payment_typed_by_someone"),
            # A void says who and why (T3), as CORE-3's Watch out asks of each void table: the void rule only checks
            # that the stamp is filled once. All three empty, or all three filled, the reason with at least one
            # character that isn't a space.
            models.CheckConstraint(
                condition=(
                    models.Q(voided_at__isnull=True, voided_by__isnull=True, void_reason="")
                    | models.Q(voided_at__isnull=False, voided_by__isnull=False, void_reason__regex=r"\S")
                ),
                name="money_payment_void_complete",
            ),
        ]
        indexes = [
            # How a drawer's cash is summed for a day, until CASH-1 links each payment to the drawer's day: the
            # account's payments between two moments. Leads with `shop`, as every index does (03 §9).
            models.Index(fields=["shop", "account", "received_at"], name="money_payment_by_account"),
        ]

    def __str__(self) -> str:
        return f"{self.method} {self.amount}"
