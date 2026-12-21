"""apps/sync/tests/test_sale_document.py — a cash sale a laptop pushes, kept by the sale document's saving code
(SALE-15; 02 §9, 03 §5.5, §6.3).

The shop's story (E2, paid in full), as SALE-2's tests tell it: on shop A's Dawa laptop (device_a), Asha (staff_a, a
seller on Dawa) sells a bag of pumba agreed at 61,000 and 0.35 kg loose at 1,310, so 459: 61,459 in cash. Here the kilo
has a floor of 1,300, so 1,310 is a bargain: with none, the floor is the list price itself (02 §9), and 1,310 would be
below it, a below_floor flag on the story's own sale. The laptop
pushes it as a `sale` document, version 1, through the push service, as the route runs it; the server keeps it whole
and answers `accepted`. What breaks a rule is kept and flagged, never refused (accept, then flag); what can't be kept at
all, a bug in the laptop's code, is set aside as invalid, and nothing of it stays. Here in `sync`, as the clock-in's
push tests are (test_clock_in.py): `sales` is the layer below, and may not import the push (ADR-0043).

Fake data only: the repo is public.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Context, Decimal, localcontext
from typing import Any

import pytest

from apps.catalog.models import SellingUnit, SellingUnitStatus
from apps.catalog.services import archive_product
from apps.control.models import Flag, FlagKind, FlagPerson
from apps.control.selectors import flag_detail
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
from apps.inventory.models import StockMovement
from apps.inventory.services import find_or_add_batch
from apps.money.models import Payment
from apps.people.models import Device, StaffMember
from apps.people.services import grant_permission
from apps.sales.models import PaymentAllocation, Sale, SaleLine
from apps.sales.tests.helpers import drawer_of, pumba_units
from apps.shops.models import Shop, Side
from apps.shops.services import add_side
from apps.sync.push import Answer, Carried, Sent, push

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

# Fake data only (rule 10): a made-up sale at a made-up time, 10:14 in Arusha, pushed a minute later.
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)
RECEIVED_AT = dt.datetime(2026, 12, 19, 7, 15, tzinfo=dt.UTC)


@pytest.fixture
def pumba(side_a: Side) -> tuple[SellingUnit, SellingUnit]:
    return pumba_units(side_a)


@pytest.fixture
def asha(staff_a: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # A seller on Dawa: she writes a sale and takes its money there (sale.write, sale.take_payment).
    give_role(staff_a, RoleTemplate.SELLER, side_a)
    return staff_a


def _payload(
    bag: SellingUnit, kilo: SellingUnit, side: Side, *, kilo_total: str = "459", total: str = "61459", cash: str = ""
) -> dict[str, Any]:
    # The story's sale as the laptop writes it: ids and numbers as text, as JSON carries them (rule 3). `kilo_total`:
    # what the laptop made the kilo line; `total` its own total; `cash` what was taken, the total unless said.
    return {
        "number": "D1-0012",
        "rounding_step": "1",
        "total": total,
        "lines": [
            {
                "id": str(uuid.uuid7()),
                "product": str(bag.product_id),
                "selling_unit": str(bag.pk),
                "quantity": "1",
                "list_price": "65000",
                "floor_price": "60000",
                "unit_price": "61000",
                "line_total": "61000",
                "batch": None,
            },
            {
                "id": str(uuid.uuid7()),
                "product": str(kilo.product_id),
                "selling_unit": str(kilo.pk),
                "quantity": "0.35",
                "list_price": "1400",
                # A bargain down to 1,310 needs a floor at or below it (02 §9): with none, it would be below the floor.
                "floor_price": "1300",
                "unit_price": "1310",
                "line_total": kilo_total,
                "batch": None,
            },
        ],
        "cash": {"payment_id": str(uuid.uuid7()), "account": str(drawer_of(side).pk), "amount": cash or total},
    }


def _sent(maker: StaffMember, payload: dict[str, Any], *, seq: int = 1, carried: Carried | None = None) -> Sent:
    return Sent(
        id=uuid.uuid7(),
        type="sale",
        schema_version=1,
        device_seq=seq,
        client_time=AT_10_14,
        created_by=maker.pk,
        payload=payload,
        carried_from=carried,
    )


def _push(device: Device, sent: Sent) -> Answer:
    # The push as the route runs it: inside the laptop's shop, which its key opened.
    with shop_context(device.shop_id):
        [answer] = push(
            device,
            [sent],
            received_at=RECEIVED_AT,
            sent_at=RECEIVED_AT,
            unsent_count=0,
            app_version="2026.12.1",
            outages=[],
        )
    return answer


def _counts(shop: Shop) -> tuple[int, int, int, int, int]:
    with shop_context(shop):
        return (
            Sale.objects.count(),
            SaleLine.objects.count(),
            Payment.objects.count(),
            PaymentAllocation.objects.count(),
            StockMovement.objects.count(),
        )


def _flags(shop: Shop, kind: FlagKind) -> list[Flag]:
    with shop_context(shop):
        return list(Flag.objects.filter(kind=kind).order_by("id"))


def _named(flag: Flag) -> list[uuid.UUID]:
    with shop_context(flag.shop_id):
        return list(FlagPerson.objects.filter(flag=flag).values_list("staff_id", flat=True))


# --- the story --------------------------------------------------------------------------------------------------------


def test_e2_pushed_sale_kept(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Done when #1: kept whole, on the laptop's side, at the moment the money changed hands, and answered `accepted`
    # with no flag: Asha holds both keys on Dawa, every number agrees, and both lines are bargains above their floors.
    sent = _sent(asha, _payload(*pumba, side_a))
    answer = _push(device_a, sent)
    assert (answer.status, answer.flags) == ("accepted", [])
    assert _counts(shop_a) == (1, 2, 1, 1, 2)
    with shop_context(shop_a):
        sale = Sale.objects.get()
        assert (sale.pk, sale.side_id, sale.number, sale.total, sale.paid) == (
            sent.id,
            side_a.pk,
            "D1-0012",
            Decimal("61459"),
            Decimal("61459"),
        )
        assert (sale.device_id, sale.device_seq, sale.created_by_id) == (device_a.pk, 1, asha.pk)
        assert (sale.occurred_at, sale.client_time, sale.received_at) == (AT_10_14, AT_10_14, RECEIVED_AT)
        assert Payment.objects.get().account_id == drawer_of(side_a).pk
        assert Flag.objects.count() == 0


def test_pushed_twice_same_answer(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The answer was lost on the way, so the laptop sends the sale again: the first answer again, and nothing doubled,
    # not its cash, not its stock (03 §5.5).
    sent = _sent(asha, _payload(*pumba, side_a))
    _push(device_a, sent)
    again = _push(device_a, sent)
    assert (again.status, again.first) == ("duplicate", "accepted")
    assert _counts(shop_a) == (1, 2, 1, 1, 2)


# --- the laptop's numbers kept (Jack: B) ------------------------------------------------------------------------------


def test_laptop_total_kept_and_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Done when #2: the laptop made the kilo line 460 where the server makes 459, and Asha took 61,460. The sale keeps
    # 61,460, the money that changed hands; a total_mismatch flag about the sale says both, on Dawa, naming Asha, and
    # the answer names it.
    answer = _push(device_a, _sent(asha, _payload(*pumba, side_a, kilo_total="460", total="61460")))
    assert answer.status == "accepted"
    [flag] = _flags(shop_a, FlagKind.TOTAL_MISMATCH)
    assert answer.flags == [{"id": str(flag.pk), "kind": "total_mismatch"}]
    with shop_context(shop_a):
        sale = Sale.objects.get()
        assert (sale.total, sale.paid, Payment.objects.get().amount) == (
            Decimal("61460"),
            Decimal("61460"),
            Decimal("61460"),
        )
    assert (flag.subject_type, flag.subject_id, flag.side_id) == ("sale", sale.pk, side_a.pk)
    assert (flag.expected, flag.actual, flag.difference) == (Decimal("61459"), Decimal("61460"), Decimal("1"))
    assert _named(flag) == [asha.pk]
    # Its page names the receipt, so the manager can find the paper in the customer's hand.
    with shop_context(shop_a):
        assert flag_detail(flag, viewer=asha).facts.receipt == "D1-0012"


# --- set aside: a bug in the laptop's code ----------------------------------------------------------------------------


def test_lines_not_adding_up_invalid(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The lines say 61,459, the laptop's total 61,460: which one the customer paid can't be told.
    answer = _push(device_a, _sent(asha, _payload(*pumba, side_a, total="61460")))
    assert (answer.status, answer.fields) == ("invalid", {"total": ["sale.total_not_lines"]})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)


def test_cash_not_the_total_invalid(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A cash sale is paid in full until DEBT-5: less would be credit, which this shape can't say.
    answer = _push(device_a, _sent(asha, _payload(*pumba, side_a, cash="61000")))
    assert (answer.status, answer.fields) == ("invalid", {"cash": ["sale.paid_not_total"]})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)


def test_wrong_shape_invalid(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # No cash, and a price as no number: the shape names both, with DRF's own codes.
    payload = _payload(*pumba, side_a)
    del payload["cash"]
    payload["lines"][0]["unit_price"] = "elfu sitini"
    answer = _push(device_a, _sent(asha, payload))
    assert (answer.status, answer.fields) == ("invalid", {"cash": ["required"], "lines.0.unit_price": ["invalid"]})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)


def test_amounts_too_big_invalid_never_retry(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A laptop bug: 20,000,000 kg at 65,000, whose amount fits no money column. Answered `invalid`, set aside, never
    # `retry`, which would bring the same sale back at every push, with every record behind it waiting (the review).
    payload = _payload(*pumba, side_a)
    payload["lines"][1] |= {"quantity": "20000000", "list_price": "65000"}
    answer = _push(device_a, _sent(asha, payload))
    assert (answer.status, answer.fields) == ("invalid", {"lines.1": ["sale.amount_too_big"]})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)


def test_line_id_another_shop_holds_is_taken(
    shop_a: Shop,
    shop_b: Shop,
    side_a: Side,
    side_b: Side,
    device_a: Device,
    asha: StaffMember,
    staff_b: StaffMember,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # A line's id is the laptop's own (03 §6.2). One shop B's sale already holds clashes in the database, never
    # overwriting shop B's line: `id.taken`, the same answer as for any id of another shop's, telling nothing of it (03
    # §5.4); nothing kept here, and shop B's sale as it was (SALE-2's note).
    with shop_context(shop_b):
        their_laptop = Device.objects.create(
            shop=shop_b, home_side=side_b, name="Laptop ya Pembejeo", code=1, key_hash="b" * 64
        )
    theirs = _payload(*pumba_units(side_b), side_b)
    assert _push(their_laptop, _sent(staff_b, theirs)).status == "accepted"
    ours = _payload(*pumba, side_a)
    ours["lines"][0]["id"] = theirs["lines"][0]["id"]
    answer = _push(device_a, _sent(asha, ours))
    assert (answer.status, answer.code, answer.fields) == ("invalid", "id.taken", {})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)
    assert _counts(shop_b) == (1, 2, 1, 1, 2)


def test_payment_id_used_again_invalid(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A second sale naming the first one's payment: a bug in the laptop's code, which makes a new id for each payment.
    # Answered beside the cash, never as the sale's own id taken, which would say "the same sale again" (SALE-2's note).
    first = _payload(*pumba, side_a)
    _push(device_a, _sent(asha, first))
    second = _payload(*pumba, side_a)
    second["cash"]["payment_id"] = first["cash"]["payment_id"]
    answer = _push(device_a, _sent(asha, second, seq=2))
    assert (answer.status, answer.fields) == ("invalid", {"cash.payment_id": ["unique"]})
    assert _counts(shop_a) == (1, 2, 1, 1, 2)


def test_another_shops_lot_invalid(
    shop_a: Shop,
    side_a: Side,
    side_b: Side,
    device_a: Device,
    asha: StaffMember,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # A lot of shop B is no lot here: does_not_exist beside the line's batch, as for a product (03 §5.4).
    their_bag, _ = pumba_units(side_b, tracks_batches=True)
    with shop_context(side_b.shop_id):
        their_lot = find_or_add_batch(
            their_bag.product, lot_number="LT-B", expiry_date=dt.date(2027, 6, 30), received_at=AT_10_14, by=None
        )
    payload = _payload(*pumba, side_a)
    payload["lines"][0]["batch"] = str(their_lot.pk)
    answer = _push(device_a, _sent(asha, payload))
    assert (answer.status, answer.fields) == ("invalid", {"lines.0.batch": ["does_not_exist"]})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)


def test_thread_precision_never_refuses_a_right_total(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Python keeps its decimal settings per thread, and other code may lower them: at 5 digits, 61,000 + 1,308,690 would
    # be 1,369,700, not the laptop's 1,369,690, and a right sale would be refused as sale.total_not_lines. The laptop's
    # total is added up with 40 digits, as every sum of a sale is (SALE-1, SALE-2; the review).
    payload = _payload(*pumba, side_a, kilo_total="1308690", total="1369690")
    payload["lines"][1]["quantity"] = "999"
    with localcontext(Context(prec=5)):
        answer = _push(device_a, _sent(asha, payload))
    assert (answer.status, answer.fields) == ("accepted", {})


def test_another_shops_product_invalid(
    shop_a: Shop,
    shop_b: Shop,
    side_a: Side,
    side_b: Side,
    device_a: Device,
    asha: StaffMember,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # A product and a drawer of shop B are no rows here: the same answer as ones that never were, telling nothing of
    # shop B (03 §5.4); both named at once, as every mistake is (ADR-0040, the review).
    their_bag, _ = pumba_units(side_b)
    payload = _payload(*pumba, side_a)
    payload["lines"][0]["product"] = str(their_bag.product_id)
    payload["lines"][0]["selling_unit"] = str(their_bag.pk)
    payload["cash"]["account"] = str(drawer_of(side_b).pk)
    answer = _push(device_a, _sent(asha, payload))
    assert (answer.status, answer.fields) == (
        "invalid",
        {
            "lines.0.product": ["does_not_exist"],
            "lines.0.selling_unit": ["does_not_exist"],
            "cash.account": ["does_not_exist"],
        },
    )
    assert _counts(shop_a) == (0, 0, 0, 0, 0)
    assert _counts(shop_b) == (0, 0, 0, 0, 0)


def test_another_shops_drawer_invalid(
    shop_a: Shop,
    side_a: Side,
    side_b: Side,
    device_a: Device,
    asha: StaffMember,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # The lines all right, the cash into shop B's drawer: no drawer here, and nothing kept, in either shop.
    payload = _payload(*pumba, side_a)
    payload["cash"]["account"] = str(drawer_of(side_b).pk)
    answer = _push(device_a, _sent(asha, payload))
    assert (answer.status, answer.fields) == ("invalid", {"cash.account": ["does_not_exist"]})
    assert _counts(shop_a) == (0, 0, 0, 0, 0)


# --- keys: flagged, never refused (MONEY-1, SYNC-5) -------------------------------------------------------------------


def test_no_sale_write_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Done when #4: Juma may take money on Dawa but was never given sale.write: his sale is kept, one flag names him.
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.SALE_TAKE_PAYMENT, side=side_a, by=None)
    answer = _push(device_a, _sent(staff_a, _payload(*pumba, side_a)))
    assert answer.status == "accepted"
    [flag] = _flags(shop_a, FlagKind.PERMISSION_BREAK)
    assert _named(flag) == [staff_a.pk]
    assert _counts(shop_a) == (1, 2, 1, 1, 2)


def test_no_take_payment_flagged(
    shop_a: Shop,
    side_a: Side,
    device_a: Device,
    staff_a: StaffMember,
    give_role: GiveRole,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # An Order writer writes orders and takes no money (sale.write alone): a cash sale in her name is kept, and flagged.
    give_role(staff_a, RoleTemplate.ORDER_WRITER, side_a)
    answer = _push(device_a, _sent(staff_a, _payload(*pumba, side_a)))
    assert answer.status == "accepted"
    assert len(_flags(shop_a, FlagKind.PERMISSION_BREAK)) == 1
    assert _counts(shop_a) == (1, 2, 1, 1, 2)


def test_both_keys_missing_one_flag(
    shop_a: Shop, side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Juma holds no key at all on Dawa: one rule broken, a sale he may not make, so one flag; the sale kept.
    answer = _push(device_a, _sent(staff_a, _payload(*pumba, side_a)))
    assert answer.status == "accepted"
    assert len(_flags(shop_a, FlagKind.PERMISSION_BREAK)) == 1
    assert _counts(shop_a) == (1, 2, 1, 1, 2)


# --- a rescued sale (SYNC-12) -----------------------------------------------------------------------------------------


def test_carried_sale_on_its_own_side(
    shop_a: Shop,
    side_a: Side,
    device_a: Device,
    asha: StaffMember,
    staff_a2: StaffMember,
    give_role: GiveRole,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # Done when #6: the Dawa laptop is dying; Neema, Vyakula's manager, loads its rescue file on the Vyakula laptop. The
    # sale Asha made on Dawa is Dawa's: on Dawa's side, its cash in Dawa's drawer, its goods off Dawa's shelf; and
    # Asha's keys are read on Dawa, where she holds them, so no flag. The Vyakula laptop is the one whose key sent it.
    with shop_context(shop_a):
        foods = add_side(shop=shop_a, code="V", name="Vyakula", by=None)
        vyakula_laptop = Device.objects.create(
            shop=shop_a, home_side=foods, name="Laptop ya Vyakula", code=2, key_hash="c" * 64
        )
    give_role(staff_a2, RoleTemplate.MANAGER, foods)
    rescued = Carried(device=device_a.pk, device_seq=1, loaded_by=staff_a2.pk)
    answer = _push(vyakula_laptop, _sent(asha, _payload(*pumba, side_a), carried=rescued))
    assert (answer.status, answer.flags) == ("accepted", [])
    with shop_context(shop_a):
        sale = Sale.objects.get()
        assert (sale.side_id, sale.device_id) == (side_a.pk, vyakula_laptop.pk)
        assert Payment.objects.get().account_id == drawer_of(side_a).pk
        shelves = set(StockMovement.objects.values_list("location__side_id", flat=True))
        assert Flag.objects.count() == 0
    assert shelves == {side_a.pk}


# --- what only the server can check: flagged, the sale kept (accept, then flag) ---------------------------------------


def _one_flag(shop: Shop, kind: FlagKind, answer: Answer, seller: StaffMember, side: Side) -> Flag:
    # The sale kept, and one flag of `kind` about it, on its side, naming its seller, in the laptop's answer.
    assert answer.status == "accepted"
    assert _counts(shop) == (1, 2, 1, 1, 2)
    [flag] = _flags(shop, kind)
    with shop_context(shop):
        sale = Sale.objects.get()
    assert (flag.subject_type, flag.subject_id, flag.side_id) == ("sale", sale.pk, side.pk)
    assert _named(flag) == [seller.pk]
    assert {"id": str(flag.pk), "kind": kind.value} in answer.flags
    return flag


def test_archived_product_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Done when #5: Baba archived the pumba this morning; the Dawa laptop, offline, still sold it at 10:14. The money
    # changed hands, so the sale is kept, and a manager is told.
    bag, kilo = pumba
    with shop_context(shop_a):
        archive_product(bag.product, version=bag.product.version, reason="Haiuzwi tena", by=None)
    answer = _push(device_a, _sent(asha, _payload(bag, kilo, side_a)))
    _one_flag(shop_a, FlagKind.NOT_FOR_SALE, answer, asha, side_a)
    assert _flags(shop_a, FlagKind.BELOW_FLOOR) == []


def test_archived_unit_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The kilo was taken off the counter (archived), the bag still sold: a sale by the kilo is flagged all the same.
    bag, kilo = pumba
    with shop_context(shop_a):
        SellingUnit.objects.filter(pk=kilo.pk).update(status=SellingUnitStatus.ARCHIVED)
    answer = _push(device_a, _sent(asha, _payload(bag, kilo, side_a)))
    _one_flag(shop_a, FlagKind.NOT_FOR_SALE, answer, asha, side_a)


def test_product_off_the_side_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A feed sold only on Vyakula, sold on the Dawa laptop: Dawa's shelf and drawer have no such product. Kept, flagged.
    with shop_context(shop_a):
        foods = add_side(shop=shop_a, code="V", name="Vyakula", by=None)
    feed_bag, feed_kilo = pumba_units(foods, "Chakula cha kuku")
    answer = _push(device_a, _sent(asha, _payload(feed_bag, feed_kilo, side_a)))
    _one_flag(shop_a, FlagKind.NOT_FOR_SALE, answer, asha, side_a)


def test_below_floor_flagged(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # E2: the bag at 59,000, under its floor of 60,000, and no approval travels with a sale before SALE-6. Kept at the
    # price the customer paid, and flagged (M5): one flag about the sale, however many of its lines are below.
    bag, kilo = pumba
    payload = _payload(bag, kilo, side_a, total="59459")
    payload["lines"][0] |= {"unit_price": "59000", "line_total": "59000"}
    answer = _push(device_a, _sent(asha, payload))
    _one_flag(shop_a, FlagKind.BELOW_FLOOR, answer, asha, side_a)
    assert _flags(shop_a, FlagKind.NOT_FOR_SALE) == []


def test_a_sale_breaking_both_rules_gets_both_flags(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The pumba archived, and its bag sold below its floor: two rules, two flags about the one sale, each its own kind,
    # so each is closed for its own reason.
    bag, kilo = pumba
    with shop_context(shop_a):
        archive_product(bag.product, version=bag.product.version, reason="Haiuzwi tena", by=None)
    payload = _payload(bag, kilo, side_a, total="59459")
    payload["lines"][0] |= {"unit_price": "59000", "line_total": "59000"}
    answer = _push(device_a, _sent(asha, payload))
    assert answer.status == "accepted"
    assert sorted(flag["kind"] for flag in answer.flags) == ["below_floor", "not_for_sale"]


def test_total_mismatch_with_a_step_of_50(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A shop that rounds to 50: 0.35 × 1,310 = 458.5, so 450 on the server, and its list amount 490, so 500. A laptop
    # that rounded the line up to 500 took 61,500: kept, and the flag says the server's 61,450 beside it.
    payload = _payload(*pumba, side_a, kilo_total="500", total="61500")
    payload["rounding_step"] = "50"
    answer = _push(device_a, _sent(asha, payload))
    assert answer.status == "accepted"
    [flag] = _flags(shop_a, FlagKind.TOTAL_MISMATCH)
    assert (flag.expected, flag.actual) == (Decimal("61450"), Decimal("61500"))


def test_a_refused_sale_leaves_no_catalog_flag(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The pumba archived, and the cash not the total: refused, all of it rolled back, so no not_for_sale flag about a
    # sale that was never kept; only the push's own invalid_document flag about its line.
    bag, kilo = pumba
    with shop_context(shop_a):
        archive_product(bag.product, version=bag.product.version, reason="Haiuzwi tena", by=None)
    answer = _push(device_a, _sent(asha, _payload(bag, kilo, side_a, cash="61000")))
    assert answer.status == "invalid"
    assert _flags(shop_a, FlagKind.NOT_FOR_SALE) == []
    assert len(_flags(shop_a, FlagKind.INVALID_DOCUMENT)) == 1
