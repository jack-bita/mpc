"""apps/money/services.py — every write to the money tables (02 §10, 03 §5.5): today a cash payment kept, and a wrong
one voided (MONEY-1).

    10:14  a customer pays 12,000 cash for two bottles of dawa ya kupe; Asha takes it into side D's drawer:
           take_cash_payment(...)  → Payment  side D · Droo D · cash · 12,000 · Asha · 10:14
    10:20  it was typed 120,000 by mistake; Meneja voids it, "Sifuri moja zaidi", and the right one is taken again:
           void_payment(...)       → the same row, its stamp filled once, never changed again

Neither asks a permission key: the document that calls them asks who may. A sale pushed from a laptop (post_sale,
SALE-15) asks sale.take_payment in the push, flagging, never refusing, from offline (03 §5.5), so a payment alone never
refuses money already taken at the counter; a cancel (SALE-11) asks who may void, with the owner's answer (OWN-11). Each
still checks that every row it links to is the shop's (T1), as a bug in the calling code must fail loudly, never write
across shops.

No line in the change log: a payment is made on the laptop inside its sale and never pulled back (03 §6.1). Each
service's transaction.atomic() joins the document's own block (a sale's recording_changes), as a savepoint.
"""

import datetime as dt
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import MONEY_TOP
from apps.core.tenancy import ShopMismatch, current_shop
from apps.money.models import Payment, PaymentMethod
from apps.people.models import StaffMember
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, PaymentAccountStatus, Side


def take_cash_payment(
    *,
    payment_id: uuid.UUID,
    side: Side,
    account: PaymentAccount,
    amount: Decimal,
    received_by: StaffMember,
    received_at: dt.datetime,
    by: StaffMember,
) -> Payment:
    """Keep money a customer handed over in cash (02 §10): `amount` for `side`, into `account`, the side's cash drawer,
    taken by `received_by` at `received_at`. `payment_id`: the UUIDv7 the laptop made, so the same payment sent twice
    clashes and never makes two (03 §5.4). `by`: who typed it, often the same person as `received_by`. Read inside the
    side's shop. Refuses, beside the amount: one that isn't a whole number of shillings above 0
    (payment.amount_invalid), or one past what the column holds (payment.amount_too_big); beside the account: one that
    isn't a cash drawer (payment.not_cash_drawer), one archived (payment.account_archived), or one that doesn't serve
    the side (payment.account_not_for_side). A row of another shop is a server error (T1). Returns the row as saved."""
    # T1 first, before anything is read: a side of a shop other than the one open, or an account or a person of another
    # shop than the side's, is a bug in the calling code, never a person's mistake.
    if side.shop_id != current_shop():
        raise ShopMismatch("take_cash_payment was given a side of another shop.")
    if account.shop_id != side.shop_id:
        raise ShopMismatch("take_cash_payment was given an account of another shop.")
    if received_by.shop_id != side.shop_id or by.shop_id != side.shop_id:
        raise ShopMismatch("take_cash_payment was given a person of another shop.")
    # A moment with no time zone is a bug too: 10:14 where? It would be read as the server's own zone, hours off.
    if received_at.tzinfo is None:
        raise ValueError("take_cash_payment was given a received_at with no time zone.")
    with transaction.atomic():
        # The account read afresh and locked until the commit, the light lock (backend rules): Meneja archiving the
        # drawer at this very moment either comes first, and is refused below, or waits until this payment is kept. No
        # service archives a drawer yet (MONEY-2's screen will); the test of the wait writes the UPDATE it will.
        # The same spot in 03 §5.5's lock order as CASH-1's drawer session, which will lock the drawer's day here.
        fresh = PaymentAccount.objects.select_for_update(no_key=True).get(pk=account.pk)
        # The boxes, all together, so a person who got two wrong sees both at once, each beside its own (ADR-0040).
        errors: dict[str, list[ValidationError]] = {}
        # As the table's rule holds, named here, beside the amount. A Decimal only, never a float (rule 3), and finite:
        # NaN compares as nothing. to_integral_value() drops the places without rounding the check away: 12000.50 is
        # not whole.
        if (
            not isinstance(amount, Decimal)
            or not amount.is_finite()
            or amount <= 0
            or amount != amount.to_integral_value()
        ):
            errors["amount"] = [ValidationError("A payment is a whole amount above 0.", code="payment.amount_invalid")]
        elif amount >= MONEY_TOP:
            # Past numeric(14,2): PostgreSQL would refuse it with an error of its own, which names no box.
            errors["amount"] = [ValidationError("A payment this big can't be kept.", code="payment.amount_too_big")]
        # Cash goes into a drawer, never a Lipa Namba or a bank: the drawer's count (CASH-3) must hold it.
        if fresh.kind != PaymentAccountKind.CASH_DRAWER:
            errors["account"] = [ValidationError("Cash goes into a cash drawer.", code="payment.not_cash_drawer")]
        elif fresh.status != PaymentAccountStatus.ACTIVE:
            # A drawer the shop stopped using is counted by nobody: money kept in it would never be found.
            errors["account"] = [ValidationError("This drawer is no longer used.", code="payment.account_archived")]
        elif not PaymentAccountSide.objects.filter(account=fresh, side=side).exists():
            # Side D's money in side F's drawer: each side counts its own drawer, and D's would come out short.
            errors["account"] = [
                ValidationError("This drawer doesn't take this side's money.", code="payment.account_not_for_side")
            ]
        if errors:
            raise ValidationError(errors)
        # Kept with no places past the point: a laptop may send "12000.000", whole, and numeric(14,2)'s own check in
        # full_clean would refuse its third place with Django's code, not ours. Exact, never a rounding: the check above
        # already found it whole.
        amount = amount.to_integral_value()
        row = Payment(
            id=payment_id,
            shop_id=side.shop_id,
            side=side,
            account=fresh,
            method=PaymentMethod.CASH,
            amount=amount,
            received_by=received_by,
            received_at=received_at,
            created_by=by,
        )
        # The row's own checks last, as a guard on what the boxes above already asked: an id taken in this shop.
        row.full_clean()
        # An INSERT, never an UPDATE: an id another row holds, of this shop or another, clashes loudly and never
        # overwrites it (03 §5.4).
        row.save(force_insert=True)
    return row


def void_payment(payment: Payment, *, reason: str, by: StaffMember) -> Payment:
    """Void a payment kept wrong (02 §10, T2): 120,000 typed for 12,000, "Sifuri moja zaidi". The row stays, its void
    stamp filled once with who, when and why, and counts for nothing; the right payment is taken again. Never brought
    back. `by`: who voids it. Read inside the payment's shop. A payment voided already, by this request sent twice or by
    someone a moment before, is answered as it was voided, never stamped again (CORE-3's Watch out, 03 §5.5). Refuses,
    beside the reason: none, or spaces alone (payment.reason_missing), even for a payment voided already: the reason is
    asked first, as void_advance asks it, so a retry sends its reason again. A payment or a person of another shop is a
    server error (T1). Returns the row as saved.

    Today a payment does nothing beside itself, so voiding it only stamps it. "Voiding reverses everything the payment
    did" (02 §10): SALE-2's allocations and SALE-11's cancel grow this, in the same transaction."""
    # T1 first, before anything is read: the void rule in the database checks only that the stamp is filled whole, so
    # whoever voids being of the payment's shop is this check, which the table can't make with one column.
    if payment.shop_id != current_shop():
        raise ShopMismatch("void_payment was given a payment of another shop.")
    if by.shop_id != payment.shop_id:
        raise ShopMismatch("void_payment was given a person of another shop.")
    # Spaces around a reason say nothing, and "  " is no reason (T3); the table's rule refuses one too.
    reason = reason.strip()
    if not reason:
        raise ValidationError(
            {"reason": [ValidationError("A voided payment says why.", code="payment.reason_missing")]}
        )
    with transaction.atomic():
        # The stamp, filled once, by one guarded UPDATE, as an advance's (void_advance): only while the payment isn't
        # voided, so two voids never both write it. A second void at the same moment waits for the first's row lock,
        # then PostgreSQL reads the row again, finds it voided, and updates nothing. Never save(), which AppendOnly
        # refuses; the void trigger lets this UPDATE change the stamp and nothing else (ADR-0021).
        Payment.objects.filter(pk=payment.pk, voided_at__isnull=True).update(
            voided_at=timezone.now(), voided_by=by, void_reason=reason
        )
        # Read back as it is now: voided by this request, or by the same one sent before, its answer lost, or by
        # someone a moment before, whose stamp is then answered.
        return Payment.objects.get(pk=payment.pk)
