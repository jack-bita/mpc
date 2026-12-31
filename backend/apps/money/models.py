"""apps/money/models.py — the money tables (02 §10): the payments a customer hands over (MONEY-1), and a drawer's day,
which each cash payment joins (CASH-1).

A Payment is money a customer gave the shop, kept as it landed: which side it was for, into which account, how much,
who took it and when. A customer buys two bottles of dawa ya kupe on the Dawa side for 12,000 and pays cash; Asha takes
it into side D's drawer at 10:14:

    Payment  side D · Droo D · cash · 12,000 · received by Asha · 10:14 · not voided

Money, so a ledger (rule 2, T2): written once, never changed or deleted. A wrong one is voided, once, with who, when and
why, and stays in the book struck through; the right one is a new row. AppendOnly (CORE-3) refuses a second save() and
any delete() in Python, and the trigger in this table's migration refuses the same in PostgreSQL, all but the void
stamp, filled once (ADR-0021).

A DrawerSession is one drawer's day (M9): what lay in the drawer in the morning, and, through the payments that name it,
what came in since. Asha counts 20,000 in side D's drawer at 07:12, before that sale:

    DrawerSession  side D · Droo D · 19 Dec · open · 20,000 · opened by Asha · 07:12 · on Laptop ya Dawa

Not a ledger: a day moves on, from open to counted, confirmed and approved (CASH-3, CASH-4). An Editable, whose trigger
writes each change to the edit history (ADR-0036), never deleted (rule 7).

Cash only for now. The other columns 02 §10 names come with the cards that need them: a day's count (CASH-3) and its
approval (CASH-4), mobile money and bank with their transaction code and an offline duplicate (MONEY-3), the cash change
of a payment too big (MONEY-4), who paid (DEBT-1, DEBT-6), and an approval of a void (SALE-6 builds Approval).

Written only by open_drawer, take_cash_payment and void_payment (apps/money/services.py). Who may do each is the
document's question that calls them (a drawer's opening, CASH-1; a sale, SALE-2; a cancel, SALE-11); the rules here are
the ones the tables keep whoever writes, the last guard (03 §5.6).
"""

from django.db import models
from django.db.models.functions import Floor

from apps.catalog.models import MONEY_TOP
from apps.control.facts import FlagFacts
from apps.core.models import AppendOnly, Editable
from apps.shops.models import PaymentAccount, Side


class PaymentMethod(models.TextChoices):
    # How the money came (02 §10). Cash alone for now: MONEY-3 adds mobile money and bank, which need a transaction
    # code (M2), and SALE-13's exchange adds returned goods. A new method is a new choice and a new migration, as the
    # table's rule below lists the known ones.
    CASH = "cash", "Cash"


class DrawerSessionStatus(models.TextChoices):
    # How far a drawer's day has come (02 §10). Open alone for now: CASH-3 adds `counted`, and CASH-4 `confirmed` and
    # `approved`. A new status is a new choice and a new migration, as the table's rule below lists the known ones.
    OPEN = "open", "Open"


class DrawerSession(Editable):
    # One drawer's day (02 §10, M9). Editable, built on ShopScoped (CORE-4): `id`, made by the server, as a day may be
    # opened from any laptop, or made by a payment; `shop`, `created_at` and `created_by`; and the version and the who
    # and when of its last change, as a payment may make the day and an opening fill it later.

    # The shop, as ShopScoped has it, but with no index of its own: the one-day rule below is an index that leads with
    # `shop`, so one on `shop` alone would serve no read, as for the change log (apps/core/models.py).
    shop = models.ForeignKey("shops.Shop", on_delete=models.PROTECT, related_name="+", db_index=False)
    # Whose day it is: each side counts its own drawer, and its approval is the side's day (02 §10). PROTECT: nothing is
    # deleted.
    side = models.ForeignKey(Side, on_delete=models.PROTECT, related_name="+", db_index=False)
    # The cash drawer. That it is one, active, and serves this side, the service checks: the table can't read the
    # account's row or its sides.
    account = models.ForeignKey(PaymentAccount, on_delete=models.PROTECT, related_name="+", db_index=False)
    # The shop's own day (02 §1), never the server's UTC one: shop_day (apps/shops/selectors.py) says which.
    business_date = models.DateField()
    status = models.CharField(max_length=10, choices=DrawerSessionStatus, default=DrawerSessionStatus.OPEN)
    # The opening: the money in the drawer when it was counted. All four filled, or all four empty: a day a payment
    # made, which nobody has opened (yet). Empty is never 0: 0 is a drawer someone looked into and found empty.
    opening_cash = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    opened_by = models.ForeignKey(
        "people.StaffMember", on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
    # When it was counted, by the laptop's clock, as a sale's moment is (offline, it arrives hours later). An evening's
    # count adds only the cash that moved after it: a sale from before, as over midnight, is in the opening (02 §10).
    opened_at = models.DateTimeField(null=True, blank=True)
    # The laptop it was typed on, so two openings of one day can be told apart (drawer_conflict).
    opening_device = models.ForeignKey(
        "people.Device", on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )

    class Meta(Editable.Meta):
        # Built on Editable.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2). The service
        # checks the same rules first, so these only meet a bug in our own code (03 §5.6).
        constraints = [
            # M9: one day per drawer and date. Two would each hold a part of the day's cash, and neither count would be
            # right. A day of yesterday still open is another date, so it never stops today's. The message is there for
            # the code's sake, as on a side's letter: Django sends its own code with its own message.
            models.UniqueConstraint(
                fields=["shop", "account", "business_date"],
                name="money_drawersession_one_per_day",
                violation_error_code="drawer.day_taken",
                violation_error_message="This drawer already has a day of this date.",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=DrawerSessionStatus.values),
                name="money_drawersession_status_known",
                violation_error_code="drawer.status_unknown",
            ),
            # How much, who, when and which laptop, all or none: money counted by nobody could never be asked about.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        opening_cash__isnull=True,
                        opened_by__isnull=True,
                        opened_at__isnull=True,
                        opening_device__isnull=True,
                    )
                    | models.Q(
                        opening_cash__isnull=False,
                        opened_by__isnull=False,
                        opened_at__isnull=False,
                        opening_device__isnull=False,
                    )
                ),
                name="money_drawersession_opening_whole",
            ),
            # Whole shillings, 0 or more, and below the column's top, which only NaN reaches, as a payment's amount. A
            # day with no opening passes: PostgreSQL lets a check on an empty value through.
            models.CheckConstraint(
                condition=models.Q(opening_cash__gte=0, opening_cash__lt=MONEY_TOP, opening_cash=Floor("opening_cash")),
                name="money_drawersession_opening_cash_whole",
                violation_error_code="drawer.amount_invalid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.business_date}: {self.status}"

    def flag_facts(self) -> FlagFacts:
        # What a flag about this day says on its page (CTRL-4): which day it was, so the manager knows which morning's
        # money to ask about (drawer_conflict).
        return FlagFacts(drawer_day=self.business_date)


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
    # The drawer's day it is of: the day of `received_at` in the shop, in this drawer (CASH-1), so an evening's count
    # adds up that day's payments and no others. Written with the payment, never after (T2). Empty only on the payments
    # kept before CASH-1, which are never changed; take_cash_payment always fills it, and the table can't ask for it
    # without refusing those. Mobile money and bank (MONEY-3) go into no drawer, so theirs stay empty.
    drawer_session = models.ForeignKey(
        DrawerSession, on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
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
            # How a drawer's cash is summed for its day (CASH-3): the day's own payments. In place of MONEY-1's index by
            # account and moment, which stood in for it until a payment named its day, and which no read uses. Leads
            # with `shop`, as every index does (03 §9).
            models.Index(fields=["shop", "drawer_session"], name="money_payment_by_day"),
        ]

    def __str__(self) -> str:
        return f"{self.method} {self.amount}"
