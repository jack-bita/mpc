"""apps/money/tests/test_drawer_day.py — a drawer's day: opened in the morning, joined by every cash payment after it
(02 §10, M9, CASH-1).

The shop's story: at 07:12 Asha (staff_a) counts what lies in side D's drawer, 20,000, and opens the day with it. At
10:14 a customer pays her 12,000 cash, which joins that day. In the evening the count can be checked: what was there in
the morning, and what came in since. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).

First open_drawer, the one way a day is opened, then the payments that join it (take_cash_payment), then the moments
when two laptops write at once, and last the rows written straight to the table, to prove that PostgreSQL itself keeps
the rules (03 §5.6).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from apps.control.models import EditEvent
from apps.core.tenancy import ShopMismatch, shop_context
from apps.money.models import DrawerSession, DrawerSessionStatus, Payment
from apps.money.services import open_drawer, take_cash_payment
from apps.people.models import Device, StaffMember
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, PaymentAccountStatus, Shop, Side
from apps.shops.services import add_side
from tests.concurrency import in_another_transaction, wait_until_someone_waits_for_me

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): a made-up drawer, a made-up sale and made-up times. Arusha is UTC+3.
MORNING_CASH = Decimal("20000")
TWELVE_THOUSAND = Decimal("12000")
THE_DAY = dt.date(2026, 12, 19)
AT_07_12 = dt.datetime(2026, 12, 19, 4, 12, tzinfo=dt.UTC)
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)
ONE_DAY = dt.timedelta(days=1)


def _drawer(side: Side) -> PaymentAccount:
    # The side's own cash drawer, which add_side made with it (SHOP-2).
    with shop_context(side.shop_id):
        return PaymentAccountSide.objects.get(side=side, account__kind=PaymentAccountKind.CASH_DRAWER).account


def _open(side: Side, staff: StaffMember, laptop: Device, **values: object) -> tuple[DrawerSession, bool]:
    # The story's opening, through the service, inside the side's shop as a visit is; a test changes one value.
    arguments: dict[str, object] = {
        "side": side,
        "account": _drawer(side),
        "opening_cash": MORNING_CASH,
        "opened_by": staff,
        "opened_at": AT_07_12,
        "device": laptop,
    }
    arguments.update(values)
    with shop_context(side.shop_id):
        return open_drawer(**arguments)  # type: ignore[arg-type]


def _take(side: Side, staff: StaffMember, **values: object) -> Payment:
    # The story's payment: 12,000 at 10:14, taken and typed by `staff`.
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


def _days(shop: Shop) -> list[DrawerSession]:
    # Every drawer's day the shop keeps, the oldest first.
    with shop_context(shop):
        return list(DrawerSession.objects.order_by("business_date", "created_at"))


def _codes(refusal: pytest.ExceptionInfo[ValidationError]) -> dict[str, list[str]]:
    # Each box's codes, as the one error shape sends them (ADR-0040).
    return {box: [error.code or "" for error in errors] for box, errors in refusal.value.error_dict.items()}


# open_drawer, the one way a day is opened.


def test_opened_once_with_who_when_and_how_much(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, staff_a2: StaffMember, device_a: Device
) -> None:
    # The story: 20,000 counted at 07:12 by Asha, on the Dawa laptop. A second opening of the same day changes nothing:
    # the first stands, and the caller is told it wasn't the one that counts, to flag it (drawer_conflict).
    day, opened = _open(side_a, staff_a, device_a)
    assert opened
    [kept] = _days(shop_a)
    assert kept.pk == day.pk
    assert (kept.side_id, kept.account_id, kept.business_date) == (side_a.pk, _drawer(side_a).pk, THE_DAY)
    assert (kept.opening_cash, kept.opened_by_id, kept.opened_at) == (MORNING_CASH, staff_a.pk, AT_07_12)
    assert (kept.opening_device_id, kept.status) == (device_a.pk, DrawerSessionStatus.OPEN)
    again, opened = _open(side_a, staff_a2, device_a, opening_cash=Decimal("25000"))
    assert not opened
    assert (again.pk, again.opening_cash, again.opened_by_id) == (day.pk, MORNING_CASH, staff_a.pk)
    [kept] = _days(shop_a)
    assert (kept.opening_cash, kept.opened_by_id, kept.version) == (MORNING_CASH, staff_a.pk, 1)


def test_yesterday_not_counted_never_stops_today(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device
) -> None:
    # Jack (30 Dec 2026): nobody counted yesterday's drawer, and the shop still opens this morning. Yesterday stays
    # open, not counted, for a manager to deal with (CASH-4).
    yesterday, _ = _open(side_a, staff_a, device_a, opened_at=AT_07_12 - ONE_DAY, opening_cash=Decimal("15000"))
    today, opened = _open(side_a, staff_a, device_a)
    assert opened
    assert [day.pk for day in _days(shop_a)] == [yesterday.pk, today.pk]
    assert [day.status for day in _days(shop_a)] == [DrawerSessionStatus.OPEN, DrawerSessionStatus.OPEN]
    assert [day.opening_cash for day in _days(shop_a)] == [Decimal("15000"), MORNING_CASH]


def test_an_empty_drawer_opens_with_zero(shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # The owner took everything last evening: 0 is a real count, so it is kept as one, not as "nobody opened it".
    _open(side_a, staff_a, device_a, opening_cash=Decimal("0"))
    [day] = _days(shop_a)
    assert (day.opening_cash, day.opened_by_id) == (Decimal("0"), staff_a.pk)


@pytest.mark.parametrize("amount", [Decimal("-500"), Decimal("20000.50"), Decimal("NaN"), 20000.0])
def test_opening_is_whole_shillings(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device, amount: object
) -> None:
    # Coins and notes are whole shillings, and never below 0; NaN is no number, and a float is never money (rule 3).
    with pytest.raises(ValidationError) as refusal:
        _open(side_a, staff_a, device_a, opening_cash=amount)
    assert _codes(refusal) == {"opening_cash": ["drawer.amount_invalid"]}
    assert _days(shop_a) == []


def test_opening_past_the_column_refused(shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # A slip of many zeros, past what numeric(14,2) holds: refused with our own code, not PostgreSQL's overflow, which
    # the push would answer with `retry`, and the laptop would send it for ever.
    with pytest.raises(ValidationError) as refusal:
        _open(side_a, staff_a, device_a, opening_cash=Decimal("1000000000000"))
    assert _codes(refusal) == {"opening_cash": ["drawer.amount_too_big"]}
    assert _days(shop_a) == []


def test_whole_opening_with_extra_zeros_kept(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device
) -> None:
    # Code that calls the service may hand it 20000.000: still 20,000, so it is kept, never refused for its places. A
    # laptop's document can't carry it: its shape takes two places at most (documents.py).
    _open(side_a, staff_a, device_a, opening_cash=Decimal("20000.000"))
    [day] = _days(shop_a)
    assert day.opening_cash == MORNING_CASH


def test_only_the_sides_own_cash_drawer_opens(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device
) -> None:
    # A Lipa Namba has no notes to count, side F's drawer is not side D's, and a drawer the shop stopped using is
    # counted by nobody: each refused beside the account, with the code a payment into it is refused with.
    with shop_context(shop_a):
        lipa = PaymentAccount.objects.create(
            shop=shop_a, kind=PaymentAccountKind.MOBILE_MONEY, name="Lipa Namba", provider="M-Pesa", number="000000"
        )
        PaymentAccountSide.objects.create(shop=shop_a, account=lipa, side=side_a)
        vyakula = add_side(shop=shop_a, code="F", name="Vyakula", by=None)
    for account, code in ((lipa, "payment.not_cash_drawer"), (_drawer(vyakula), "payment.account_not_for_side")):
        with pytest.raises(ValidationError) as refusal:
            _open(side_a, staff_a, device_a, account=account)
        assert _codes(refusal) == {"account": [code]}
    drawer = _drawer(side_a)
    with shop_context(shop_a):
        PaymentAccount.objects.filter(pk=drawer.pk).update(status=PaymentAccountStatus.ARCHIVED)
    with pytest.raises(ValidationError) as refusal:
        _open(side_a, staff_a, device_a, account=drawer)
    assert _codes(refusal) == {"account": ["payment.account_archived"]}
    assert _days(shop_a) == []


def test_another_shops_rows_refused(
    shop_a: Shop,
    side_a: Side,
    staff_a: StaffMember,
    device_a: Device,
    side_b: Side,
    staff_b: StaffMember,
) -> None:
    # T1: shop B's drawer, person or laptop named on shop A's opening is a bug in the calling code, refused loudly
    # before anything is read; and so is shop A's side while shop B is open.
    with shop_context(side_b.shop_id):
        device_b = Device.objects.create(
            shop_id=side_b.shop_id, home_side=side_b, name="Laptop ya Pembejeo", code=1, key_hash="b" * 64
        )
    for values in ({"account": _drawer(side_b)}, {"opened_by": staff_b}, {"device": device_b}):
        with pytest.raises(ShopMismatch):
            _open(side_a, staff_a, device_a, **values)
    with shop_context(side_b.shop_id), pytest.raises(ShopMismatch):
        open_drawer(
            side=side_a,
            account=_drawer(side_a),
            opening_cash=MORNING_CASH,
            opened_by=staff_a,
            opened_at=AT_07_12,
            device=device_a,
        )
    assert _days(shop_a) == []


def test_opened_at_needs_a_time_zone(shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # 07:12 where? Read in the server's own zone, an opening near midnight could land on the wrong day: a bug, refused.
    with pytest.raises(ValueError, match="time zone"):
        _open(side_a, staff_a, device_a, opened_at=dt.datetime(2026, 12, 19, 7, 12))
    assert _days(shop_a) == []


# The payments that join a day.


def test_cash_joins_the_day_of_its_date(shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # Each payment joins the day of its own date in the shop, never the server's UTC date: 23:50 and 00:10 in Arusha
    # are both 19 Dec in UTC, and two different days in the shop. A day still open since yesterday takes nothing of
    # today's.
    first, _ = _open(side_a, staff_a, device_a)
    second, _ = _open(side_a, staff_a, device_a, opened_at=AT_07_12 + ONE_DAY)
    morning = _take(side_a, staff_a)
    late = _take(side_a, staff_a, received_at=dt.datetime(2026, 12, 19, 20, 50, tzinfo=dt.UTC))
    after_midnight = _take(side_a, staff_a, received_at=dt.datetime(2026, 12, 19, 21, 10, tzinfo=dt.UTC))
    with shop_context(shop_a):
        assert set(Payment.objects.filter(drawer_session=first)) == {morning, late}
        assert set(Payment.objects.filter(drawer_session=second)) == {after_midnight}
    assert len(_days(shop_a)) == 2


def test_cash_with_no_opening_makes_the_day(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # Nobody opened the drawer, and 12,000 is already in it: the money is never refused (03 §5.5) and never outside a
    # day. The day it makes says that nobody opened it. The next payment joins the same day.
    payment = _take(side_a, staff_a)
    [day] = _days(shop_a)
    assert (day.side_id, day.account_id, day.business_date) == (side_a.pk, _drawer(side_a).pk, THE_DAY)
    assert (day.opening_cash, day.opened_by_id, day.opened_at, day.opening_device_id) == (None, None, None, None)
    assert (day.status, day.created_by_id) == (DrawerSessionStatus.OPEN, staff_a.pk)
    another = _take(side_a, staff_a)
    assert (payment.drawer_session_id, another.drawer_session_id) == (day.pk, day.pk)
    assert len(_days(shop_a)) == 1


def test_a_refused_payment_makes_no_day(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # An id taken already is refused after the day is found: the day goes back with it, all or nothing.
    payment_id = uuid.uuid7()
    _take(side_a, staff_a, payment_id=payment_id)
    with pytest.raises(ValidationError):
        _take(side_a, staff_a, payment_id=payment_id, received_at=AT_10_14 + ONE_DAY)
    assert [day.business_date for day in _days(shop_a)] == [THE_DAY]


def test_a_later_opening_fills_the_day(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, staff_a2: StaffMember, device_a: Device
) -> None:
    # The sale of another laptop reached the server first, and made the day. The opening that comes after it fills that
    # very day, so there are never two, and the edit history says who filled it (ADR-0036).
    payment = _take(side_a, staff_a2)
    day, opened = _open(side_a, staff_a, device_a)
    assert opened
    [kept] = _days(shop_a)
    assert kept.pk == day.pk == payment.drawer_session_id
    assert (kept.opening_cash, kept.opened_by_id, kept.opened_at) == (MORNING_CASH, staff_a.pk, AT_07_12)
    assert (kept.opening_device_id, kept.version, kept.updated_by_id) == (device_a.pk, 2, staff_a.pk)
    with shop_context(shop_a):
        [line] = EditEvent.objects.filter(subject_type="drawer_session", subject_id=day.pk)
    assert line.created_by_id == staff_a.pk


# Two laptops at the same moment.


@pytest.mark.parametrize("cash_first", [True, False])
@pytest.mark.django_db(transaction=True)
def test_opening_and_cash_at_once_make_one_day(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, staff_a2: StaffMember, device_a: Device, cash_first: bool
) -> None:
    # An opening and a sale from two laptops reach the server in the same second, in either order. The second waits for
    # the first's lock on the drawer, then finds its day: one day, opened, with the payment in it. Without the lock both
    # would find no day, and the slower would break the unique rule, a server error the push answers with `retry`.
    def opening() -> object:
        return _open(side_a, staff_a, device_a)

    def cash() -> object:
        return _take(side_a, staff_a2)

    first, second = (cash, opening) if cash_first else (opening, cash)
    with transaction.atomic():
        first()
        thread, ended = in_another_transaction(second)
        wait_until_someone_waits_for_me()
    thread.join()
    assert not isinstance(ended[0], BaseException), ended
    [day] = _days(shop_a)
    assert (day.opening_cash, day.opened_by_id) == (MORNING_CASH, staff_a.pk)
    with shop_context(shop_a):
        assert Payment.objects.get().drawer_session_id == day.pk


@pytest.mark.django_db(transaction=True)
def test_two_openings_at_once_keep_the_first(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, staff_a2: StaffMember, device_a: Device
) -> None:
    # Two laptops of the Dawa side, both offline all morning, send their openings in the same second. The second waits,
    # finds the day opened, and changes nothing: it is told so, never given an error.
    with transaction.atomic():
        _open(side_a, staff_a, device_a)
        thread, ended = in_another_transaction(lambda: _open(side_a, staff_a2, device_a, opening_cash=Decimal("25000")))
        wait_until_someone_waits_for_me()
    thread.join()
    [answered] = ended
    assert isinstance(answered, tuple), answered
    day, opened = answered
    assert (day.opening_cash, day.opened_by_id, opened) == (MORNING_CASH, staff_a.pk, False)
    [kept] = _days(shop_a)
    assert (kept.opening_cash, kept.opened_by_id) == (MORNING_CASH, staff_a.pk)


# The table's own rules, past any service: what a bug in our own code could write.


def _row(side: Side, **values: object) -> DrawerSession:
    # A day nobody opened, written straight to the table; a test changes one value.
    fields: dict[str, object] = {
        "shop_id": side.shop_id,
        "side": side,
        "account": _drawer(side),
        "business_date": THE_DAY,
    }
    fields.update(values)
    with shop_context(side.shop_id):
        return DrawerSession.objects.create(**fields)


def test_database_keeps_one_day_per_drawer_and_date(shop_a: Shop, side_a: Side) -> None:
    # M9: two rows for one drawer and date would each hold a part of the day's cash, and neither count would be right.
    _row(side_a)
    _row(side_a, business_date=THE_DAY + ONE_DAY)  # the next day is another row
    with pytest.raises(IntegrityError, match="one_per_day"), transaction.atomic():
        _row(side_a)


def test_database_keeps_an_opening_whole(side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # How much, who, when and which laptop: all four, or none. 20,000 with nobody's name could never be asked about.
    whole: dict[str, object] = {
        "opening_cash": MORNING_CASH,
        "opened_by": staff_a,
        "opened_at": AT_07_12,
        "opening_device": device_a,
    }
    for missing in whole:
        with pytest.raises(IntegrityError, match="opening_whole"), transaction.atomic():
            _row(side_a, **{**whole, missing: None})
    _row(side_a, **whole)


@pytest.mark.parametrize("amount", [Decimal("-1"), Decimal("20000.50")])
def test_database_keeps_opening_whole_shillings(
    side_a: Side, staff_a: StaffMember, device_a: Device, amount: Decimal
) -> None:
    with pytest.raises(IntegrityError, match="opening_cash_whole"), transaction.atomic():
        _row(side_a, opening_cash=amount, opened_by=staff_a, opened_at=AT_07_12, opening_device=device_a)


def test_database_refuses_nan(side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # PostgreSQL's NaN sorts above every number, so "0 or more" alone would let it in; the rule's top refuses it. Django
    # refuses NaN before it reaches the table, so the test writes it with plain SQL, as a job past the ORM could.
    day = _row(side_a, opening_cash=MORNING_CASH, opened_by=staff_a, opened_at=AT_07_12, opening_device=device_a)
    with (
        connection.cursor() as cursor,
        pytest.raises(IntegrityError, match="opening_cash_whole"),
        transaction.atomic(),
    ):
        cursor.execute("UPDATE money_drawersession SET opening_cash = 'NaN' WHERE id = %s", [day.pk])


def test_database_keeps_the_status_known(side_a: Side) -> None:
    # A status no screen reads would be a day no one counts and no one approves.
    with pytest.raises(IntegrityError, match="status_known"), transaction.atomic():
        _row(side_a, status="closed")


def test_database_never_deletes_a_day(shop_a: Shop, side_a: Side) -> None:
    # Rule 7: nothing is deleted. A day with payments is held by them; one with none only by this rule.
    day = _row(side_a)
    with shop_context(shop_a), pytest.raises(IntegrityError), transaction.atomic():
        DrawerSession.objects.filter(pk=day.pk).delete()


def test_a_payment_never_moves_to_another_day(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device
) -> None:
    # T2: which day a payment is of is written once, with the payment. Moved to yesterday's, it would make one day's
    # count short and the other's over, with no trace why.
    payment = _take(side_a, staff_a)
    yesterday, _ = _open(side_a, staff_a, device_a, opened_at=AT_07_12 - ONE_DAY)
    with shop_context(shop_a), pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.filter(pk=payment.pk).update(drawer_session=yesterday)
