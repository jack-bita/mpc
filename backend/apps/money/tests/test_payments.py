"""apps/money/tests/test_payments.py — a cash payment kept, and voided once (02 §10, MONEY-1).

The shop's story: a customer buys two bottles of dawa ya kupe on shop A's Dawa side (side_a) for 12,000 and pays cash;
Asha (staff_a) takes it into side D's drawer at 10:14. The server keeps one row, never changed; a wrong one is voided
once, with who, when and why. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).

These first tests write rows straight to the table, past any service, to prove that PostgreSQL itself keeps the rules
(03 §5.6): whatever code writes, a payment is never changed or deleted, and its void stamp is whole.
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.tenancy import shop_context
from apps.money.models import Payment, PaymentMethod
from apps.people.models import StaffMember
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, Shop, Side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): a made-up sale's money and a made-up time.
TWELVE_THOUSAND = Decimal("12000")
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)  # 10:14 in Arusha (UTC+3)


def _drawer(side: Side) -> PaymentAccount:
    # The side's own cash drawer, which add_side made with it (SHOP-2).
    with shop_context(side.shop_id):
        return PaymentAccountSide.objects.get(side=side, account__kind=PaymentAccountKind.CASH_DRAWER).account


def _row(side: Side, by: StaffMember, **values: object) -> Payment:
    # A payment written straight to the table, past the service: what a bug in our own code could write.
    fields: dict[str, object] = {
        "shop_id": side.shop_id,
        "side": side,
        "account": _drawer(side),
        "method": PaymentMethod.CASH,
        "amount": TWELVE_THOUSAND,
        "received_by": by,
        "received_at": AT_10_14,
        "created_by": by,
    }
    fields.update(values)
    with shop_context(side.shop_id):
        return Payment.objects.create(**fields)


def test_payment_update_fails_in_database(side_a: Side, staff_a: StaffMember) -> None:
    # T2: money taken is never changed, whatever sends the change: PostgreSQL itself refuses an amount turned into
    # 120,000, even by an UPDATE that skips save().
    payment = _row(side_a, staff_a)
    with shop_context(side_a.shop_id), pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.filter(pk=payment.pk).update(amount=Decimal("120000"))


def test_payment_delete_fails_in_database(side_a: Side, staff_a: StaffMember) -> None:
    # Rule 7: nothing is deleted, a payment least of all: the drawer's count would come out short with no trace why.
    payment = _row(side_a, staff_a)
    with shop_context(side_a.shop_id), pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.filter(pk=payment.pk).delete()


def test_void_stamp_fills_once_in_database(side_a: Side, staff_a: StaffMember) -> None:
    # The one change the trigger lets through: the stamp, filled once. A second stamp, or a stamp that also changes the
    # amount, is refused.
    payment = _row(side_a, staff_a)
    with shop_context(side_a.shop_id):
        Payment.objects.filter(pk=payment.pk).update(
            voided_at=timezone.now(), voided_by=staff_a, void_reason="Sifuri moja zaidi"
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            Payment.objects.filter(pk=payment.pk).update(void_reason="Sababu nyingine")
    other = _row(side_a, staff_a)
    with shop_context(side_a.shop_id), pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.filter(pk=other.pk).update(
            voided_at=timezone.now(), voided_by=staff_a, void_reason="Kosa", amount=Decimal("1000")
        )


def test_void_stamp_needs_who_and_why_in_database(side_a: Side, staff_a: StaffMember) -> None:
    # T3: a void says who and why. A stamp with no reason, a reason of spaces alone, or no "who" is refused by the
    # table's own rule, not only by the service.
    payment = _row(side_a, staff_a)
    with shop_context(side_a.shop_id):
        for stamp in (
            {"voided_at": timezone.now(), "voided_by": staff_a, "void_reason": ""},
            {"voided_at": timezone.now(), "voided_by": staff_a, "void_reason": "   "},
            {"voided_at": timezone.now(), "voided_by": None, "void_reason": "Kosa"},
        ):
            with pytest.raises(IntegrityError, match="void_complete"), transaction.atomic():
                Payment.objects.filter(pk=payment.pk).update(**stamp)


def test_database_keeps_amount_whole_above_zero(side_a: Side, staff_a: StaffMember) -> None:
    # Past the service, the table still refuses an amount of 0, below 0, or with cents (M1, whole shillings).
    for amount in (Decimal("0"), Decimal("-500"), Decimal("12000.50")):
        with pytest.raises(IntegrityError, match="amount_whole_above_zero"), transaction.atomic():
            _row(side_a, staff_a, amount=amount)


def test_database_keeps_the_method_known(side_a: Side, staff_a: StaffMember) -> None:
    # A method no screen or report reads would be money lost from every total.
    with pytest.raises(IntegrityError, match="method_known"), transaction.atomic():
        _row(side_a, staff_a, method="credit")  # M4: credit is never a payment method


def test_payment_is_kept_as_written(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # The row reads back as it went in, its id the one the laptop made (03 §5.4).
    payment_id = uuid.uuid7()
    _row(side_a, staff_a, id=payment_id)
    with shop_context(shop_a):
        kept = Payment.objects.get(pk=payment_id)
    assert (kept.side_id, kept.account_id, kept.amount) == (side_a.pk, _drawer(side_a).pk, TWELVE_THOUSAND)
    assert (kept.received_by_id, kept.received_at, kept.voided_at) == (staff_a.pk, AT_10_14, None)
