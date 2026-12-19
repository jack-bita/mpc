"""apps/money/services.py — every write to the money tables (02 §10, 03 §5.5): today a cash payment kept, and a wrong
one voided (MONEY-1).

    10:14  a customer pays 12,000 cash for two bottles of dawa ya kupe; Asha takes it into side D's drawer:
           take_cash_payment(...)  → Payment  side D · Droo D · cash · 12,000 · Asha · 10:14
    10:20  it was typed 120,000 by mistake; Meneja voids it, "Sifuri moja zaidi", and the right one is taken again:
           void_payment(...)       → the same row, its stamp filled once, never changed again

No route calls these yet, so neither asks a permission key: the document that calls them asks who may. A sale (SALE-2)
asks sale.take_payment, refusing online and flagging from offline (03 §5.5), so a payment alone never refuses money
already taken at the counter; a cancel (SALE-11) asks who may void, with the owner's answer (OWN-11). Each still checks
that every row it links to is the shop's (T1), as a bug in the calling code must fail loudly, never write across shops.

No line in the change log: a payment is made on the laptop inside its sale and never pulled back (03 §6.1). Each
service's transaction.atomic() joins the document's own block (a sale's recording_changes), as a savepoint.
"""

import datetime as dt
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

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
        # drawer at this very moment either comes first, and is refused below, or waits until this payment is kept.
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
