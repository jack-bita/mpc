"""apps/sync/tests/test_drawer_opening_document.py — a drawer's opening a laptop pushes, kept by the drawer_opening
document's saving code (CASH-1; 02 §10, 03 §5.5, §6.3).

The shop's story: the internet is down all morning. At 07:12 Asha (staff_a, a seller on Dawa) counts 20,000 in Dawa's
drawer and opens it on the Dawa laptop (device_a); at 10:14 she sells a bag of pumba for 61,000 cash. When the internet
comes back, the laptop pushes both, through the push service, as the route runs it: one drawer's day, opened by Asha,
with that payment in it. An opening that breaks a rule is kept and flagged, never refused (accept, then flag); one that
can't be kept at all, a bug in the laptop's code, is set aside as invalid, and nothing of it stays. Here in `sync`, as
the sale's push tests are: `money` is a layer below, and may not import the push (ADR-0043).

Fake data only: the repo is public.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from apps.control.models import Flag, FlagKind, FlagPerson
from apps.control.selectors import flag_detail
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
from apps.money.models import DrawerSession, Payment
from apps.people.models import Device, StaffMember
from apps.people.services import grant_permission
from apps.sales.tests.helpers import drawer_of, pumba_units
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, Shop, Side
from apps.shops.services import add_side
from apps.sync.push import Answer, Carried, Sent, push

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

# Fake data only (rule 10): a made-up morning in Arusha (UTC+3), pushed at 11:00, when the internet came back.
MORNING_CASH = Decimal("20000")
THE_DAY = dt.date(2026, 12, 19)
AT_07_12 = dt.datetime(2026, 12, 19, 4, 12, tzinfo=dt.UTC)
AT_07_20 = dt.datetime(2026, 12, 19, 4, 20, tzinfo=dt.UTC)
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)
RECEIVED_AT = dt.datetime(2026, 12, 19, 8, 0, tzinfo=dt.UTC)


@pytest.fixture
def asha(staff_a: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # A seller on Dawa: she sells, takes the money, and may count her drawer, so she may open it too (drawer.count).
    give_role(staff_a, RoleTemplate.SELLER, side_a)
    return staff_a


@pytest.fixture
def neema(staff_a2: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # Another seller on Dawa, at the side's second laptop.
    give_role(staff_a2, RoleTemplate.SELLER, side_a)
    return staff_a2


@pytest.fixture
def second_laptop(shop_a: Shop, side_a: Side) -> Device:
    # Dawa's other laptop: with no internet, neither knows what the other has opened.
    with shop_context(shop_a):
        return Device.objects.create(shop=shop_a, home_side=side_a, name="Laptop ya Dawa 2", code=2, key_hash="d" * 64)


def _opening(
    maker: StaffMember,
    side: Side,
    *,
    seq: int = 1,
    at: dt.datetime = AT_07_12,
    carried: Carried | None = None,
    **values: object,
) -> Sent:
    # The story's opening as the laptop writes it: the drawer's id and the amount, as text (rule 3); a test changes one.
    payload: dict[str, Any] = {"account": str(drawer_of(side).pk), "opening_cash": "20000"}
    payload.update(values)
    return Sent(
        id=uuid.uuid7(),
        type="drawer_opening",
        schema_version=1,
        device_seq=seq,
        client_time=at,
        created_by=maker.pk,
        payload=payload,
        carried_from=carried,
    )


def _sale(maker: StaffMember, side: Side, *, seq: int) -> Sent:
    # One bag of pumba at 61,000, paid in cash into the side's drawer at 10:14.
    bag, _kilo = pumba_units(side)
    line = {
        "id": str(uuid.uuid7()),
        "product": str(bag.product_id),
        "selling_unit": str(bag.pk),
        "quantity": "1",
        "list_price": "65000",
        "floor_price": "60000",
        "unit_price": "61000",
        "line_total": "61000",
        "batch": None,
    }
    return Sent(
        id=uuid.uuid7(),
        type="sale",
        schema_version=1,
        device_seq=seq,
        client_time=AT_10_14,
        created_by=maker.pk,
        payload={
            "number": "D1-0012",
            "rounding_step": "1",
            "total": "61000",
            "lines": [line],
            "cash": {"payment_id": str(uuid.uuid7()), "account": str(drawer_of(side).pk), "amount": "61000"},
        },
    )


def _push(device: Device, *sent: Sent) -> list[Answer]:
    # The push as the route runs it: inside the laptop's shop, which its key opened.
    with shop_context(device.shop_id):
        return push(
            device,
            list(sent),
            received_at=RECEIVED_AT,
            sent_at=RECEIVED_AT,
            unsent_count=0,
            app_version="2026.12.1",
            outages=[],
        )


def _days(shop: Shop) -> list[DrawerSession]:
    with shop_context(shop):
        return list(DrawerSession.objects.order_by("business_date"))


def _flags(shop: Shop, kind: FlagKind) -> list[Flag]:
    with shop_context(shop):
        return list(Flag.objects.filter(kind=kind).order_by("id"))


def _named(flag: Flag) -> list[uuid.UUID]:
    # Those the flag names, in the order it names them.
    with shop_context(flag.shop_id):
        return list(FlagPerson.objects.filter(flag=flag).order_by("id").values_list("staff_id", flat=True))


# --- the story --------------------------------------------------------------------------------------------------------


def test_opening_then_sale_from_offline(shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember) -> None:
    # Done when #1: both made with no internet, and pushed together: one drawer's day, opened at 07:12 by the laptop's
    # clock, not at 11:00, when the server heard of it; the sale's cash in that day; nothing flagged.
    answers = _push(device_a, _opening(asha, side_a, seq=1), _sale(asha, side_a, seq=2))
    assert [(answer.status, answer.flags) for answer in answers] == [("accepted", []), ("accepted", [])]
    [day] = _days(shop_a)
    assert (day.side_id, day.account_id, day.business_date) == (side_a.pk, drawer_of(side_a).pk, THE_DAY)
    assert (day.opening_cash, day.opened_by_id, day.opened_at) == (MORNING_CASH, asha.pk, AT_07_12)
    assert day.opening_device_id == device_a.pk
    with shop_context(shop_a):
        assert Payment.objects.get().drawer_session_id == day.pk
        assert Flag.objects.count() == 0


def test_pushed_twice_same_answer(shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember) -> None:
    # The answer was lost on the way, so the laptop sends the opening again: the first answer again. Never read as a
    # second opening, which would raise a drawer_conflict naming Asha against herself.
    opening = _opening(asha, side_a)
    _push(device_a, opening)
    [again] = _push(device_a, opening)
    assert (again.status, again.first, again.flags) == ("duplicate", "accepted", [])
    assert len(_days(shop_a)) == 1
    assert _flags(shop_a, FlagKind.DRAWER_CONFLICT) == []


def test_opening_after_another_laptops_sale_fills_the_day(
    shop_a: Shop, side_a: Side, device_a: Device, second_laptop: Device, asha: StaffMember, neema: StaffMember
) -> None:
    # Neema's laptop found the internet first, so her sale made the day before Asha's opening came. The opening fills
    # it: the usual story of two laptops, so nobody is flagged.
    _push(second_laptop, _sale(neema, side_a, seq=1))
    [answer] = _push(device_a, _opening(asha, side_a))
    assert (answer.status, answer.flags) == ("accepted", [])
    [day] = _days(shop_a)
    assert (day.opening_cash, day.opened_by_id) == (MORNING_CASH, asha.pk)


# --- opened twice: the first counts, both numbers to the manager ------------------------------------------------------


def test_second_opening_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, second_laptop: Device, asha: StaffMember, neema: StaffMember
) -> None:
    # Done when #3: Asha opened Dawa with 20,000 on one laptop, and Neema with 25,000 on the other, both offline. Asha's
    # reached the server first, so it stands, though Neema's laptop says she typed hers earlier: which is right, nobody
    # here can know. One flag about the day, on Dawa, says both amounts and names both; the laptop's answer names it.
    _push(device_a, _opening(asha, side_a, at=AT_07_20))
    [answer] = _push(second_laptop, _opening(neema, side_a, at=AT_07_12, opening_cash="25000"))
    assert answer.status == "accepted"
    [day] = _days(shop_a)
    assert (day.opening_cash, day.opened_by_id, day.opened_at) == (MORNING_CASH, asha.pk, AT_07_20)
    [flag] = _flags(shop_a, FlagKind.DRAWER_CONFLICT)
    assert answer.flags == [{"id": str(flag.pk), "kind": "drawer_conflict"}]
    assert (flag.subject_type, flag.subject_id, flag.side_id) == ("drawer_session", day.pk, side_a.pk)
    assert (flag.expected, flag.actual) == (MORNING_CASH, Decimal("25000"))
    # The first opener first: the page says whose amount is whose by this order.
    assert _named(flag) == [asha.pk, neema.pk]
    # Its page says which day, so the manager knows which morning to ask about.
    with shop_context(shop_a):
        assert flag_detail(flag, viewer=asha).facts.drawer_day == THE_DAY


def test_opened_twice_by_one_person_named_once(
    shop_a: Shop, side_a: Side, device_a: Device, second_laptop: Device, asha: StaffMember
) -> None:
    # Asha moved to the other laptop, which didn't know, and typed the morning's money again: one flag, and one name.
    _push(device_a, _opening(asha, side_a))
    _push(second_laptop, _opening(asha, side_a, at=AT_07_20))
    [flag] = _flags(shop_a, FlagKind.DRAWER_CONFLICT)
    assert (flag.expected, flag.actual) == (MORNING_CASH, MORNING_CASH)
    assert _named(flag) == [asha.pk]


# --- the key: flagged, never refused (SYNC-5) -------------------------------------------------------------------------


def test_no_drawer_count_flagged(shop_a: Shop, side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # Done when #5: Juma may take money on Dawa, but not count its drawer. What he counted is kept, as the shop is
    # already selling from that drawer, and one flag names him.
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.SALE_TAKE_PAYMENT, side=side_a, by=None)
    [answer] = _push(device_a, _opening(staff_a, side_a))
    assert answer.status == "accepted"
    [day] = _days(shop_a)
    assert (day.opening_cash, day.opened_by_id) == (MORNING_CASH, staff_a.pk)
    [flag] = _flags(shop_a, FlagKind.PERMISSION_BREAK)
    assert _named(flag) == [staff_a.pk]


# --- set aside: a bug in the laptop's code ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "code"),
    [
        ("20000.50", "drawer.amount_invalid"),
        ("-500", "drawer.amount_invalid"),
        # An empty box is never read as 0: the sheet asks for the number, and the server refuses one that isn't there.
        (None, "null"),
        ("", "invalid"),
        ("elfu ishirini", "invalid"),
        ("NaN", "invalid"),
        ("1000000000000", "max_whole_digits"),
    ],
)
def test_wrong_amount_invalid(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, amount: str | None, code: str
) -> None:
    # Set aside for a manager, never `retry`, which would bring it back at every push with every record behind it.
    [answer] = _push(device_a, _opening(asha, side_a, opening_cash=amount))
    assert (answer.status, answer.fields) == ("invalid", {"opening_cash": [code]})
    assert _days(shop_a) == []


def test_wrong_drawer_or_amount_invalid(
    shop_a: Shop, side_a: Side, side_b: Side, device_a: Device, asha: StaffMember
) -> None:
    # Done when #5: another shop's drawer is no row here, the same answer as one that never was (03 §5.4); Vyakula's
    # drawer isn't Dawa's to open, and a Lipa Namba holds no notes to count. A wrong amount is named beside them.
    with shop_context(shop_a):
        foods = add_side(shop=shop_a, code="V", name="Vyakula", by=None)
        lipa = PaymentAccount.objects.create(
            shop=shop_a, kind=PaymentAccountKind.MOBILE_MONEY, name="Lipa Namba", provider="M-Pesa", number="000000"
        )
        PaymentAccountSide.objects.create(shop=shop_a, account=lipa, side=side_a)
    wrong = [
        (drawer_of(side_b), "does_not_exist"),
        (drawer_of(foods), "payment.account_not_for_side"),
        (lipa, "payment.not_cash_drawer"),
    ]
    for seq, (account, code) in enumerate(wrong, start=1):
        [answer] = _push(device_a, _opening(asha, side_a, seq=seq, account=str(account.pk)))
        assert (answer.status, answer.fields) == ("invalid", {"account": [code]})
    [answer] = _push(device_a, _opening(asha, side_a, seq=4, account=str(lipa.pk), opening_cash="-500"))
    assert answer.fields == {"opening_cash": ["drawer.amount_invalid"], "account": ["payment.not_cash_drawer"]}
    assert _days(shop_a) == []


# --- a rescued opening (SYNC-12) --------------------------------------------------------------------------------------


def test_carried_opening_on_its_own_side(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, staff_a2: StaffMember, give_role: GiveRole
) -> None:
    # The Dawa laptop is dying; Neema, Vyakula's manager, loads its rescue file on the Vyakula laptop. The opening Asha
    # typed on Dawa opens Dawa's drawer, not Vyakula's, and names the laptop it was typed on; and Asha's key is read on
    # Dawa, where she holds it, so nothing is flagged.
    with shop_context(shop_a):
        foods = add_side(shop=shop_a, code="V", name="Vyakula", by=None)
        vyakula_laptop = Device.objects.create(
            shop=shop_a, home_side=foods, name="Laptop ya Vyakula", code=2, key_hash="c" * 64
        )
    give_role(staff_a2, RoleTemplate.MANAGER, foods)
    rescued = Carried(device=device_a.pk, device_seq=1, loaded_by=staff_a2.pk)
    [answer] = _push(vyakula_laptop, _opening(asha, side_a, carried=rescued))
    assert (answer.status, answer.flags) == ("accepted", [])
    [day] = _days(shop_a)
    assert (day.side_id, day.account_id, day.opening_device_id) == (side_a.pk, drawer_of(side_a).pk, device_a.pk)
    with shop_context(shop_a):
        assert Flag.objects.count() == 0
