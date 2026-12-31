"""apps/money/services.py — every write to the money tables (02 §10, 03 §5.5): a drawer's day opened (CASH-1), a cash
payment kept in it, and a wrong one voided (MONEY-1).

    07:12  Asha counts 20,000 in side D's drawer, before the first customer:
           open_drawer(...)        → DrawerSession  side D · Droo D · 19 Dec · 20,000 · Asha · 07:12
    10:14  a customer pays 12,000 cash for two bottles of dawa ya kupe; Asha takes it into side D's drawer:
           take_cash_payment(...)  → Payment  side D · Droo D · cash · 12,000 · Asha · 10:14, of that day
    10:20  it was typed 120,000 by mistake; Meneja voids it, "Sifuri moja zaidi", and the right one is taken again:
           void_payment(...)       → the same row, its stamp filled once, never changed again

None asks a permission key: the document that calls them asks who may. A sale pushed from a laptop (post_sale,
SALE-15) asks sale.take_payment in the push, flagging, never refusing, from offline (03 §5.5), so a payment alone never
refuses money already taken at the counter; a cancel (SALE-11) asks who may void, with the owner's answer (OWN-11). Each
still checks that every row it links to is the shop's (T1), as a bug in the calling code must fail loudly, never write
across shops.

The drawer's row is the one lock both an opening and a payment take first, so the drawer's day is found or made by one
of them at a time: two laptops at the same moment make one day, never two (M9).

An opening writes its day's line in the shop's change log, so every laptop knows the drawer is open at its next sync
(record_change, 03 §6.4). No line for a payment, nor for the day it may make: a payment is made on the laptop inside its
sale and never pulled back (03 §6.1), and a day nobody has opened is on no laptop's list (drawer_session_rows,
apps/sync/selectors.py). Each service's block joins the document's own (a sale's recording_changes), as a savepoint.
"""

import datetime as dt
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import MONEY_TOP
from apps.core.changes import record_change, recording_changes
from apps.core.editing import editing
from apps.core.tenancy import ShopMismatch, current_shop
from apps.money.models import DrawerSession, Payment, PaymentMethod
from apps.people.models import Device, StaffMember
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, PaymentAccountStatus, Side
from apps.shops.selectors import shop_day


def open_drawer(
    *,
    side: Side,
    account: PaymentAccount,
    opening_cash: Decimal,
    opened_by: StaffMember,
    opened_at: dt.datetime,
    device: Device,
) -> tuple[DrawerSession, bool]:
    """Open a drawer's day (02 §10, M9): `opening_cash`, the money `opened_by` counted in `account`, `side`'s cash
    drawer, at `opened_at` on `device`, cash taken before it included. The day is the shop's date of `opened_at`. Read
    inside the side's shop. Returns the drawer's day and whether this opening is the one that counts. A day nobody has
    opened yet, made by a payment that came first, is filled by it. A day opened already keeps its first opening,
    unchanged, and answers False: its caller flags the second (drawer_conflict), as money counted is never refused. A
    day of an earlier date, still not counted, never stops this one (Jack, 30 Dec 2026). Refuses, beside the amount: one
    that isn't a whole number of shillings, 0 or more (drawer.amount_invalid), or one past what the column holds
    (drawer.amount_too_big); beside the account: what take_cash_payment refuses there. A row of another shop is a server
    error (T1)."""
    # T1 first, before anything is read, as in take_cash_payment.
    if side.shop_id != current_shop():
        raise ShopMismatch("open_drawer was given a side of another shop.")
    if account.shop_id != side.shop_id:
        raise ShopMismatch("open_drawer was given an account of another shop.")
    if opened_by.shop_id != side.shop_id:
        raise ShopMismatch("open_drawer was given a person of another shop.")
    if device.shop_id != side.shop_id:
        raise ShopMismatch("open_drawer was given a laptop of another shop.")
    business_date = shop_day(side.shop, opened_at)  # a moment with no time zone raises here
    # Joins the pushed document's own block, so the change number comes last, after the drawer and its day are locked
    # (03 §5.5).
    with recording_changes(side.shop_id):
        drawer = _locked_drawer(account)
        errors: dict[str, list[ValidationError]] = {}
        # 0 is a count, not a mistake: the owner took everything last evening.
        if not _is_whole_shillings(opening_cash) or opening_cash < 0:
            errors["opening_cash"] = [
                ValidationError("A drawer's opening is a whole amount, 0 or more.", code="drawer.amount_invalid")
            ]
        elif opening_cash >= MONEY_TOP:
            # Past numeric(14,2): PostgreSQL would refuse it with an error of its own, which names no box.
            errors["opening_cash"] = [
                ValidationError("An opening this big can't be kept.", code="drawer.amount_too_big")
            ]
        if problem := _drawer_problem(drawer, side):
            errors["account"] = [problem]
        if errors:
            raise ValidationError(errors)
        opening = {
            # No places past the point, as a payment's amount is kept: exact, never a rounding.
            "opening_cash": opening_cash.to_integral_value(),
            "opened_by": opened_by,
            "opened_at": opened_at,
            "opening_device": device,
        }
        day = _locked_day(drawer, business_date)
        if day is None:
            day = _new_day(side, drawer, business_date, by=opened_by, **opening)
            record_change(day)
            return day, True
        if day.opened_at is not None:
            # The first to reach the server counts (02 §10): which of the two is right, nobody here can know, so both
            # numbers go to the manager, never one written over the other. No line: the day the laptops hold is still
            # the day as it is.
            return day, False
        # A payment made this day before its opening arrived, as each laptop sends when it has internet. Filled through
        # editing(), so the day's version moves on and the edit history says who filled it (ADR-0036). The version is
        # the one just read, under the day's lock, so it never clashes.
        with editing(day, version=day.version, by=opened_by) as fresh:
            for box, value in opening.items():
                setattr(fresh, box, value)
        # After editing()'s own part, never inside it, as that part could roll back alone (apps/core/changes.py).
        record_change(fresh)
        return fresh, True


def _locked_drawer(account: PaymentAccount) -> PaymentAccount:
    # The account read afresh and locked until the commit, the light lock (backend rules). It does two jobs:
    # - Meneja archiving the drawer at this very moment either comes first, and is refused by _drawer_problem, or waits
    #   until this money is kept. No service archives a drawer yet (MONEY-2's screen will); the test of the wait writes
    #   the UPDATE it will.
    # - An opening and a payment, or two of either, of the same drawer take turns here, so the day looked for next is
    #   found or made by one at a time (M9). Its first place in 03 §5.5's lock order: the drawer, then its day.
    return PaymentAccount.objects.select_for_update(no_key=True).get(pk=account.pk)


def _locked_day(drawer: PaymentAccount, business_date: dt.date) -> DrawerSession | None:
    # The drawer's day of this date, or None: nobody opened it, and no payment has made it. Called only with the
    # drawer's row locked (_locked_drawer), so None stays true until the commit, and the caller may insert the day
    # without another laptop's insert breaking the unique rule. The day is locked too: a manager's approval (CASH-4)
    # will change the day itself, and no cash may land in a day while it is being approved (M8).
    return (
        DrawerSession.objects.select_for_update(no_key=True).filter(account=drawer, business_date=business_date).first()
    )


def _new_day(
    side: Side, drawer: PaymentAccount, business_date: dt.date, *, by: StaffMember, **opening: object
) -> DrawerSession:
    # The drawer's day of a date that has none, with its opening's four parts, or with none for a day a payment makes.
    # Called only where _locked_day just answered None, so it never meets a day another laptop made. An INSERT, never an
    # UPDATE, as every new row here (03 §5.4).
    day = DrawerSession(
        shop_id=side.shop_id, side=side, account=drawer, business_date=business_date, created_by=by, **opening
    )
    day.full_clean()
    day.save(force_insert=True)
    return day


def _is_whole_shillings(amount: object) -> bool:
    # A Decimal only, never a float (rule 3), and finite: NaN compares as nothing. to_integral_value() drops the places
    # without rounding the check away: 12000.50 is not whole. Above 0, or 0 too, is each caller's own rule.
    return isinstance(amount, Decimal) and amount.is_finite() and amount == amount.to_integral_value()


def _drawer_problem(account: PaymentAccount, side: Side) -> ValidationError | None:
    # Why this account can't hold this side's cash, or None. One rule for a payment and an opening, and so one set of
    # codes: a drawer that can't be opened can't be paid into, and the other way round. `account` as just read and
    # locked.
    if account.kind != PaymentAccountKind.CASH_DRAWER:
        # Cash goes into a drawer, never a Lipa Namba or a bank: the drawer's count (CASH-3) must hold it.
        return ValidationError("Cash goes into a cash drawer.", code="payment.not_cash_drawer")
    if account.status != PaymentAccountStatus.ACTIVE:
        # A drawer the shop stopped using is counted by nobody: money kept in it would never be found.
        return ValidationError("This drawer is no longer used.", code="payment.account_archived")
    if not PaymentAccountSide.objects.filter(account=account, side=side).exists():
        # Side D's money in side F's drawer: each side counts its own drawer, and D's would come out short.
        return ValidationError("This drawer doesn't take this side's money.", code="payment.account_not_for_side")
    return None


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
    taken by `received_by` at `received_at`. It joins the drawer's day of that moment's date in the shop (CASH-1); with
    no day yet, it makes one with no opening, which a later opening fills (open_drawer), so money already taken is never
    refused, and never outside a day. `payment_id`: the UUIDv7 the laptop made, so the same payment sent twice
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
    # Asked where the sale's own business date is asked (post_sale), so the two never disagree.
    business_date = shop_day(side.shop, received_at)
    with transaction.atomic():
        drawer = _locked_drawer(account)
        # The boxes, all together, so a person who got two wrong sees both at once, each beside its own (ADR-0040).
        errors: dict[str, list[ValidationError]] = {}
        # As the table's rule holds, named here, beside the amount.
        if not _is_whole_shillings(amount) or amount <= 0:
            errors["amount"] = [ValidationError("A payment is a whole amount above 0.", code="payment.amount_invalid")]
        elif amount >= MONEY_TOP:
            # Past numeric(14,2): PostgreSQL would refuse it with an error of its own, which names no box.
            errors["amount"] = [ValidationError("A payment this big can't be kept.", code="payment.amount_too_big")]
        if problem := _drawer_problem(drawer, side):
            errors["account"] = [problem]
        if errors:
            raise ValidationError(errors)
        # Kept with no places past the point: a laptop may send "12000.000", whole, and numeric(14,2)'s own check in
        # full_clean would refuse its third place with Django's code, not ours. Exact, never a rounding: the check above
        # already found it whole.
        amount = amount.to_integral_value()
        # The drawer's day of the money's own date, never today's: an offline sale of yesterday is yesterday's cash,
        # however late it arrives.
        day = _locked_day(drawer, business_date)
        if day is None:
            # Nobody has opened the drawer that day, as far as the server knows: the opening may still sit on another
            # laptop. The day says so, with its opening empty.
            day = _new_day(side, drawer, business_date, by=by)
        row = Payment(
            id=payment_id,
            shop_id=side.shop_id,
            side=side,
            account=drawer,
            method=PaymentMethod.CASH,
            amount=amount,
            received_by=received_by,
            received_at=received_at,
            drawer_session=day,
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
