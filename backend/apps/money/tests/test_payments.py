"""apps/money/tests/test_payments.py — a cash payment kept, and voided once (02 §10, MONEY-1).

The shop's story: a customer buys two bottles of dawa ya kupe on shop A's Dawa side (side_a) for 12,000 and pays cash;
Asha (staff_a) takes it into side D's drawer at 10:14. The server keeps one row, never changed; a wrong one is voided
once, with who, when and why. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).

The first tests write rows straight to the table, past any service, to prove that PostgreSQL itself keeps the rules
(03 §5.6): whatever code writes, a payment is never changed or deleted, and its void stamp is whole. Then
take_cash_payment, the one way a payment is kept, and void_payment, the one way it is voided (apps/money/services.py).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.core.tenancy import ShopMismatch, shop_context
from apps.money.models import Payment, PaymentMethod
from apps.money.services import take_cash_payment, void_payment
from apps.people.models import StaffMember
from apps.shops.models import (
    PaymentAccount,
    PaymentAccountKind,
    PaymentAccountSide,
    PaymentAccountStatus,
    Shop,
    Side,
)
from apps.shops.services import add_side
from tests.concurrency import in_another_transaction, wait_until_someone_waits_for_me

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
    # Past the service, the table still refuses an amount of 0, below 0, or with cents (whole shillings above 0, Jack,
    # 16 Nov 2026).
    for amount in (Decimal("0"), Decimal("-500"), Decimal("12000.50")):
        with pytest.raises(IntegrityError, match="amount_whole_above_zero"), transaction.atomic():
            _row(side_a, staff_a, amount=amount)


def test_database_refuses_nan(side_a: Side, staff_a: StaffMember) -> None:
    # PostgreSQL's numeric holds NaN, and NaN sorts above every number, so "above 0" alone would let it in; the rule's
    # top, below MONEY_TOP, is what refuses it. Django refuses NaN before it reaches the table, so the test writes it
    # with plain SQL, as a job writing past the ORM could.
    values = [uuid.uuid7(), side_a.shop_id, side_a.pk, _drawer(side_a).pk, staff_a.pk, staff_a.pk]
    with (
        connection.cursor() as cursor,
        pytest.raises(IntegrityError, match="amount_whole_above_zero"),
        transaction.atomic(),
    ):
        cursor.execute(
            "INSERT INTO money_payment (id, shop_id, side_id, account_id, method, amount, received_by_id,"
            " received_at, created_by_id, created_at, void_reason)"
            " VALUES (%s, %s, %s, %s, 'cash', 'NaN', %s, now(), %s, now(), '')",
            values,
        )


def test_database_keeps_the_method_known(side_a: Side, staff_a: StaffMember) -> None:
    # A method no screen or report reads would be money lost from every total.
    with pytest.raises(IntegrityError, match="method_known"), transaction.atomic():
        _row(side_a, staff_a, method="credit")  # M4: credit is never a payment method


def test_database_names_who_typed_it(side_a: Side, staff_a: StaffMember) -> None:
    # Who typed a payment is part of it, as who took the money is: a row with nobody's name could never be asked about.
    with pytest.raises(IntegrityError, match="typed_by_someone"), transaction.atomic():
        _row(side_a, staff_a, created_by=None)


def test_payment_is_kept_as_written(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # The row reads back as it went in, its id the one the laptop made (03 §5.4).
    payment_id = uuid.uuid7()
    _row(side_a, staff_a, id=payment_id)
    with shop_context(shop_a):
        kept = Payment.objects.get(pk=payment_id)
    assert (kept.side_id, kept.account_id, kept.amount) == (side_a.pk, _drawer(side_a).pk, TWELVE_THOUSAND)
    assert (kept.received_by_id, kept.received_at, kept.voided_at) == (staff_a.pk, AT_10_14, None)


# take_cash_payment, the one way a payment is kept.


def _take(side: Side, staff: StaffMember, **values: object) -> Payment:
    # The story's payment, through the service, inside the side's shop as a visit is: taken and typed by `staff`; a
    # test changes one value.
    arguments: dict[str, object] = {
        "payment_id": uuid.uuid7(),
        "side": side,
        "account": _drawer(side),
        "amount": TWELVE_THOUSAND,
        "received_by": staff,
        "received_at": AT_10_14,
        "by": staff,
    }
    arguments.update(values)
    with shop_context(side.shop_id):
        return take_cash_payment(**arguments)  # type: ignore[arg-type]


def _codes(refusal: pytest.ExceptionInfo[ValidationError]) -> dict[str, list[str]]:
    # Each box's codes, as the one error shape sends them (ADR-0040).
    return {box: [error.code or "" for error in errors] for box, errors in refusal.value.error_dict.items()}


def _kept(shop: Shop) -> int:
    with shop_context(shop):
        return Payment.objects.count()


def test_cash_payment_kept_into_the_sides_drawer(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, staff_a2: StaffMember
) -> None:
    # The story: 12,000 for side D, into D's drawer, taken by Asha at 10:14; typed by another person, who is the row's
    # created_by, while Asha is who must hold it at the count.
    payment_id = uuid.uuid7()
    _take(side_a, staff_a, payment_id=payment_id, by=staff_a2)
    with shop_context(shop_a):
        kept = Payment.objects.get(pk=payment_id)
    assert (kept.side_id, kept.account_id, kept.method, kept.amount) == (
        side_a.pk,
        _drawer(side_a).pk,
        PaymentMethod.CASH,
        TWELVE_THOUSAND,
    )
    assert (kept.received_by_id, kept.received_at, kept.created_by_id) == (staff_a.pk, AT_10_14, staff_a2.pk)
    assert (kept.voided_at, kept.voided_by_id, kept.void_reason) == (None, None, "")


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-500"), Decimal("12000.50"), Decimal("NaN"), 12000.0])
def test_amount_above_zero_and_whole(shop_a: Shop, side_a: Side, staff_a: StaffMember, amount: object) -> None:
    # Whole shillings above 0 (Jack, 16 Nov 2026): nothing, money out, cents, a number that isn't one, and a float
    # (rule 3, M1) are each refused beside the amount, and nothing is kept.
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, amount=amount)
    assert _codes(refusal) == {"amount": ["payment.amount_invalid"]}
    assert _kept(shop_a) == 0


def test_whole_amount_with_extra_zeros_kept(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # A laptop's document may carry "12000.000": still 12,000, whole, so it is kept, as 12000, never refused for its
    # places (Django's own max_decimal_places would name no code of ours).
    payment_id = uuid.uuid7()
    _take(side_a, staff_a, payment_id=payment_id, amount=Decimal("12000.000"))
    with shop_context(shop_a):
        assert Payment.objects.get(pk=payment_id).amount == TWELVE_THOUSAND


def test_amount_past_the_column_refused(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # A slip of many zeros, past what numeric(14,2) holds: refused with our own code, not PostgreSQL's overflow.
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, amount=Decimal("1000000000000"))
    assert _codes(refusal) == {"amount": ["payment.amount_too_big"]}
    assert _kept(shop_a) == 0


def test_account_must_be_a_cash_drawer(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # Cash typed into the side's Lipa Namba: no drawer's count would hold it, so it is refused beside the account.
    with shop_context(shop_a):
        lipa = PaymentAccount.objects.create(
            shop=shop_a, kind=PaymentAccountKind.MOBILE_MONEY, name="Lipa Namba", provider="M-Pesa", number="000000"
        )
        PaymentAccountSide.objects.create(shop=shop_a, account=lipa, side=side_a)
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, account=lipa)
    assert _codes(refusal) == {"account": ["payment.not_cash_drawer"]}
    assert _kept(shop_a) == 0


def test_archived_drawer_refused(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # A drawer the shop stopped using is counted by nobody: money kept in it would never be found.
    drawer = _drawer(side_a)
    with shop_context(shop_a):
        PaymentAccount.objects.filter(pk=drawer.pk).update(status=PaymentAccountStatus.ARCHIVED)
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, account=drawer)
    assert _codes(refusal) == {"account": ["payment.account_archived"]}
    assert _kept(shop_a) == 0


def test_drawer_of_another_side_refused(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # Side D's money into side F's drawer: each side counts its own drawer, and D's would come out short.
    with shop_context(shop_a):
        vyakula = add_side(shop=shop_a, code="F", name="Vyakula", by=None)
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, account=_drawer(vyakula))
    assert _codes(refusal) == {"account": ["payment.account_not_for_side"]}
    assert _kept(shop_a) == 0


def test_two_mistakes_named_together(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # A wrong amount and a wrong drawer at once: both named, each beside its own box (ADR-0040).
    with shop_context(shop_a):
        vyakula = add_side(shop=shop_a, code="F", name="Vyakula", by=None)
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, account=_drawer(vyakula), amount=Decimal("0"))
    assert _codes(refusal) == {"amount": ["payment.amount_invalid"], "account": ["payment.account_not_for_side"]}


def test_another_shops_rows_refused(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, side_b: Side, staff_b: StaffMember
) -> None:
    # T1: shop B's drawer, or a person of shop B, named on shop A's payment is a bug in the calling code, refused
    # loudly before anything is read; and so is shop A's side while shop B is open.
    for values in ({"account": _drawer(side_b)}, {"received_by": staff_b}, {"by": staff_b}):
        with pytest.raises(ShopMismatch):
            _take(side_a, staff_a, **values)
    with shop_context(side_b.shop_id), pytest.raises(ShopMismatch):
        take_cash_payment(
            payment_id=uuid.uuid7(),
            side=side_a,
            account=_drawer(side_a),
            amount=TWELVE_THOUSAND,
            received_by=staff_a,
            received_at=AT_10_14,
            by=staff_a,
        )
    assert _kept(shop_a) == 0


@pytest.mark.django_db(transaction=True)
def test_an_archive_of_the_drawer_waits_for_a_payment(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # Asha's 12,000 is being kept into side D's drawer when Meneja archives that drawer, in the same second. The archive
    # waits for the payment's lock on the drawer, so the payment is never kept into a drawer archived under it. No
    # service archives a drawer yet (MONEY-2's screen will): the plain UPDATE here is what it will write.
    drawer = _drawer(side_a)

    def archive() -> object:
        with shop_context(shop_a):
            return PaymentAccount.objects.filter(pk=drawer.pk).update(status=PaymentAccountStatus.ARCHIVED)

    with shop_context(shop_a), transaction.atomic():
        take_cash_payment(
            payment_id=uuid.uuid7(),
            side=side_a,
            account=drawer,
            amount=TWELVE_THOUSAND,
            received_by=staff_a,
            received_at=AT_10_14,
            by=staff_a,
        )
        thread, ended = in_another_transaction(archive)
        wait_until_someone_waits_for_me()
    thread.join()
    assert ended == [1]
    assert _kept(shop_a) == 1


def test_received_at_needs_a_time_zone(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # 10:14 where? A moment with no time zone would be read in the server's own, hours off: a bug, refused.
    with pytest.raises(ValueError, match="time zone"):
        _take(side_a, staff_a, received_at=dt.datetime(2026, 12, 19, 10, 14))
    assert _kept(shop_a) == 0


def test_id_taken_never_overwrites(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, side_b: Side, staff_b: StaffMember
) -> None:
    # 03 §5.4: an id the laptop made is used once. Sent again with another amount, in this shop or another, it is
    # refused, and the first payment stays as it was.
    payment_id = uuid.uuid7()
    _take(side_a, staff_a, payment_id=payment_id)
    with pytest.raises(ValidationError) as refusal:
        _take(side_a, staff_a, payment_id=payment_id, amount=Decimal("5000"))
    assert _codes(refusal) == {"id": ["unique"]}
    with pytest.raises(IntegrityError):
        _take(side_b, staff_b, payment_id=payment_id, amount=Decimal("5000"))
    with shop_context(shop_a):
        assert Payment.objects.get(pk=payment_id).amount == TWELVE_THOUSAND


# void_payment, the one way a payment is voided.

TOO_MANY_ZEROS = "Sifuri moja zaidi"


def _void(payment: Payment, by: StaffMember, reason: str = TOO_MANY_ZEROS) -> Payment:
    with shop_context(payment.shop_id):
        return void_payment(payment, reason=reason, by=by)


def test_void_stamps_the_payment_and_keeps_it(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # 120,000 typed for 12,000: voided with who, when and why. The row stays as it was, struck through; the reason is
    # kept without the spaces around it.
    payment = _take(side_a, staff_a, amount=Decimal("120000"))
    voided = _void(payment, staff_a, reason=f"  {TOO_MANY_ZEROS}  ")
    assert (voided.voided_by_id, voided.void_reason) == (staff_a.pk, TOO_MANY_ZEROS)
    assert voided.voided_at is not None
    assert (voided.amount, voided.side_id, voided.received_by_id) == (Decimal("120000"), side_a.pk, staff_a.pk)
    with shop_context(shop_a):
        assert Payment.objects.count() == 1


def test_void_once_returns_the_first_stamp(side_a: Side, staff_a: StaffMember, staff_a2: StaffMember) -> None:
    # Voided twice, by a retry whose answer was lost or by a second person: the first stamp stands and is answered,
    # never written again.
    payment = _take(side_a, staff_a)
    first = _void(payment, staff_a)
    again = _void(payment, staff_a2, reason="Mteja alirudishiwa")
    assert (again.voided_at, again.voided_by_id, again.void_reason) == (first.voided_at, staff_a.pk, TOO_MANY_ZEROS)


@pytest.mark.django_db(transaction=True)
def test_two_voids_at_once_leave_one_stamp(side_a: Side, staff_a: StaffMember, staff_a2: StaffMember) -> None:
    # Two managers void the same payment in the same second. The second waits for the first's lock on the row, then
    # finds it voided: one stamp, the first's, answered to both.
    payment = _take(side_a, staff_a)

    def second() -> object:
        return _void(payment, staff_a2, reason="Mteja alirudishiwa")

    with shop_context(side_a.shop_id), transaction.atomic():
        first = void_payment(payment, reason=TOO_MANY_ZEROS, by=staff_a)
        thread, ended = in_another_transaction(second)
        wait_until_someone_waits_for_me()
    thread.join()
    [answered] = ended
    assert isinstance(answered, Payment)
    assert (answered.voided_at, answered.voided_by_id, answered.void_reason) == (
        first.voided_at,
        staff_a.pk,
        TOO_MANY_ZEROS,
    )


def test_void_by_another_shop_refused(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, side_b: Side, staff_b: StaffMember
) -> None:
    # T1: a person of shop B voiding shop A's payment, or shop A's payment voided while shop B is open, is a bug in the
    # calling code, refused loudly; the payment still counts.
    payment = _take(side_a, staff_a)
    with pytest.raises(ShopMismatch):
        _void(payment, staff_b)
    with shop_context(side_b.shop_id), pytest.raises(ShopMismatch):
        void_payment(payment, reason=TOO_MANY_ZEROS, by=staff_a)
    with shop_context(shop_a):
        assert Payment.objects.get(pk=payment.pk).voided_at is None


@pytest.mark.parametrize("reason", ["", "   "])
def test_void_needs_a_reason(shop_a: Shop, side_a: Side, staff_a: StaffMember, reason: str) -> None:
    # T3: a void says why. None, or spaces alone, is refused beside the reason, and the payment still counts.
    payment = _take(side_a, staff_a)
    with pytest.raises(ValidationError) as refusal:
        _void(payment, staff_a, reason=reason)
    assert _codes(refusal) == {"reason": ["payment.reason_missing"]}
    with shop_context(shop_a):
        assert Payment.objects.get(pk=payment.pk).voided_at is None
