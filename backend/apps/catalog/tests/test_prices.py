"""apps/catalog/tests/test_prices.py — a selling unit's dated prices, and who may set them (02 §6, P2, CAT-2).

A price is a dated row of a selling unit, never changed: a new price is a new row (rule 2). E2's bag:

    effective_from   retail   jumla    floor    note
    today            65,000   62,000   60,000            the price on any day from today
    in ten days      67,000   64,000   62,000   Bei mpya  waits for its day, then counts

floor ≤ jumla ≤ retail (P2), each in whole shillings above 0 (Jack, 16 Nov 2026); an empty jumla is no jumla price, an
empty floor no bargaining. Of two rows on one day, the one written last counts: a typo made this morning is fixed with
one more row for today, as a setting is (CORE-4). Setting one needs `price.change` on every side the product is sold on
(Jack, CAT-1: B). The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on
Vyakula alone, the manager (staff_a2) a Manager on every side. Each test works inside `shop_context(shop_a)`, as a visit
does (CORE-2).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from pytest_django import Settings

from apps.catalog.models import Price, Product, SellingUnit, SellingUnitStatus
from apps.catalog.selectors import price_on
from apps.catalog.services import (
    StartingSide,
    add_product,
    add_selling_unit,
    archive_product,
    change_selling_unit,
    set_price,
)
from apps.catalog.tests.sql_by_hand import insert_copy
from apps.core.models import Change, ChangeOp
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people.models import StaffMember
from apps.people.services import grant_permission, suspend
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products and prices, as a shop would type them. E2's bag.
PUMBA = "Pumba ya mahindi"
LICK = "Chumvi ya ng'ombe"
RETAIL, JUMLA, FLOOR = Decimal("65000"), Decimal("62000"), Decimal("60000")

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    # Shop A's second side, beside side_a (Dawa), made the way the app makes one (SHOP-2).
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def writer(staff_a: StaffMember, foods_a: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone, as PPL-3's template gives them products and prices.
    give_role(staff_a, RoleTemplate.ORDER_WRITER, foods_a)
    return staff_a


@pytest.fixture
def manager(staff_a2: StaffMember, give_role: GiveRole) -> StaffMember:
    give_role(staff_a2, RoleTemplate.MANAGER, None)
    return staff_a2


def _bag(shop: Shop, *sides: Side, name: str = PUMBA) -> SellingUnit:
    # A product of `shop` on the sides given, with one unit, a 50 kg bag, both added by the system.
    with shop_context(shop):
        product = add_product(
            shop, product_id=uuid.uuid7(), name=name, base_unit="kg", sides=[StartingSide(s) for s in sides], by=None
        )
        return add_selling_unit(
            product,
            unit_id=uuid.uuid7(),
            name="Mfuko 50 kg",
            word_one="mfuko",
            word_many="mifuko",
            factor=Decimal("50"),
            by=None,
        )


def _set(
    unit: SellingUnit,
    by: StaffMember | None,
    retail: Decimal = RETAIL,
    jumla: Decimal | None = JUMLA,
    floor: Decimal | None = FLOOR,
    day: dt.date | None = None,
    note: str = "",
    price_id: uuid.UUID | None = None,
) -> Price:
    # set_price for `unit`, from the shop's today unless a day is given; a new id, made now, unless one is given, as a
    # form makes its id when it opens (ADR-0007).
    with shop_context(unit.shop_id):
        return set_price(
            unit,
            price_id=price_id or uuid.uuid7(),
            retail=retail,
            jumla=jumla,
            floor=floor,
            effective_from=day or shop_today(unit.shop),
            note=note,
            by=by,
        )


def _on(unit: SellingUnit, day: dt.date) -> Price | None:
    with shop_context(unit.shop_id):
        return price_on(unit, day)


def _row(unit: SellingUnit, **fields: object) -> Price:
    # An unsaved price row of `unit`, E2's by default, from today: the table's own rules are what is tried with it.
    values: dict[str, object] = {
        "shop_id": unit.shop_id,
        "selling_unit": unit,
        "retail": RETAIL,
        "jumla": JUMLA,
        "floor": FLOOR,
        "effective_from": shop_today(unit.shop),
        **fields,
    }
    return Price(**values)


def _code(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a refusal holds, filed under a field or not.
    error = refused.value
    if hasattr(error, "error_dict"):
        return {e.code for errors in error.error_dict.values() for e in errors if e.code}
    return {e.code for e in error.error_list if e.code}


def test_e2_bag_price_holds(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # E2: the bag at 65,000 retail, 62,000 jumla and a floor of 60,000. From today, today's price is that row, and who
    # set it is kept on it.
    bag = _bag(shop_a, side_a)
    price = _set(bag, manager)
    today = _on(bag, shop_today(shop_a))
    assert today is not None
    assert (today.pk, today.retail, today.jumla, today.floor, today.created_by_id) == (
        price.pk,
        RETAIL,
        JUMLA,
        FLOOR,
        manager.pk,
    )


def test_p2_floor_jumla_retail_in_order(shop_a: Shop, side_a: Side) -> None:
    # P2: floor ≤ jumla ≤ retail. A jumla price above retail, or a floor above either, is a typo: the counter would let
    # a seller bargain up, or sell jumla dearer than retail. Equal is fine; an empty jumla or floor asks nothing of it.
    bag = _bag(shop_a, side_a)
    with shop_context(shop_a):
        for fine in (
            {},
            {"jumla": RETAIL, "floor": RETAIL},
            {"jumla": None, "floor": None},
            {"jumla": None, "floor": FLOOR},
            {"jumla": JUMLA, "floor": None},
        ):
            _row(bag, **fine).full_clean()
        for wrong, code, rule in (
            ({"jumla": Decimal("66000")}, "price.jumla_above_retail", "catalog_price_jumla_not_above_retail"),
            ({"floor": Decimal("63000")}, "price.floor_above_jumla", "catalog_price_floor_not_above_jumla"),
            (
                {"jumla": None, "floor": Decimal("66000")},
                "price.floor_above_retail",
                "catalog_price_floor_not_above_retail",
            ),
        ):
            with pytest.raises(ValidationError) as refused:
                _row(bag, **wrong).full_clean()
            assert _code(refused) == {code}
            with pytest.raises(IntegrityError, match=rule), transaction.atomic():
                _row(bag, **wrong).save()


def test_each_price_mistake_beside_its_own_box(shop_a: Shop, side_a: Side) -> None:
    # Two mistakes at once are both said beside their own boxes, never one of them at the top of the form with no box
    # (CAT-5's form): jumla and the floor both above retail; or a jumla of 0 and a floor above retail. Nothing is left
    # for the table's own rules to say for the whole row (`__all__`).
    bag = _bag(shop_a, side_a)
    above = Decimal("66000")
    with shop_context(shop_a):
        for wrong, said in (
            (
                {"jumla": above, "floor": above},
                {"jumla": {"price.jumla_above_retail"}, "floor": {"price.floor_above_retail"}},
            ),
            (
                {"jumla": Decimal("0"), "floor": Decimal("70000")},
                {"jumla": {"price.jumla_invalid"}, "floor": {"price.floor_above_retail"}},
            ),
        ):
            with pytest.raises(ValidationError) as refused:
                _row(bag, **wrong).full_clean()
            codes = {field: {e.code for e in errors} for field, errors in refused.value.error_dict.items()}
            assert codes == said


def test_prices_whole_shillings_above_zero(shop_a: Shop, side_a: Side) -> None:
    # The shop's money has no cents (Jack, 16 Nov 2026): 65,000.50 is a typo, and every screen writes money without
    # them. Nothing is sold for 0 or less. Each amount refused beside its own box.
    bag = _bag(shop_a, side_a)
    with shop_context(shop_a):
        for field, code in (
            ("retail", "price.retail_invalid"),
            ("jumla", "price.jumla_invalid"),
            ("floor", "price.floor_invalid"),
        ):
            for amount in (Decimal("0"), Decimal("-1"), Decimal("1.50")):
                # The others empty, or retail's E2 amount, so no other rule breaks with the one tried.
                others: dict[str, Decimal | None] = {"retail": RETAIL, "jumla": None, "floor": None}
                with pytest.raises(ValidationError) as refused:
                    _row(bag, **{**others, field: amount}).full_clean()
                assert refused.value.message_dict.keys() == {field}
                assert _code(refused) == {code}
                with pytest.raises(IntegrityError, match=f"catalog_price_{field}"), transaction.atomic():
                    _row(bag, **{**others, field: amount}).save()
            # NaN, which PostgreSQL counts above every number, its floor equal to itself: Django refuses it before any
            # save, but SQL typed by hand doesn't, and the table refuses it all the same.
            saved = _row(bag, retail=RETAIL, jumla=None, floor=None)
            saved.save()
            with pytest.raises(IntegrityError, match=f"catalog_price_{field}"), transaction.atomic():
                insert_copy(saved, id=uuid.uuid7(), **{field: Decimal("NaN")})


def test_price_rows_never_changed_or_deleted(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Rule 2: a dated rule is a ledger. A price is never typed over, so the history says what the bag cost on any day;
    # a fix is a new row.
    bag = _bag(shop_a, side_a)
    price = _set(bag, manager)
    with shop_context(shop_a):
        with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
            Price.objects.filter(pk=price.pk).update(retail=Decimal("70000"))
        with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
            Price.objects.filter(pk=price.pk).delete()
    price.refresh_from_db()
    assert price.retail == RETAIL


def test_order_writer_on_foods_sets_a_foods_price(shop_a: Shop, foods_a: Side, writer: StaffMember) -> None:
    # Pumba is sold on Vyakula alone, where the writer holds price.change (PPL-3's template).
    bag = _bag(shop_a, foods_a)
    assert _set(bag, writer).created_by_id == writer.pk


def test_price_change_needs_the_code_on_every_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # The mineral lick is sold on both sides, at one price (spec §6): a new price reaches Dawa's counter too, so the
    # Vyakula writer may not set it; the manager may.
    lick = _bag(shop_a, side_a, foods_a, name=LICK)
    with pytest.raises(PermissionDenied):
        _set(lick, writer)
    _set(lick, manager)
    with shop_context(shop_a):
        assert Price.objects.count() == 1


def test_the_key_asked_is_price_change(shop_a: Shop, foods_a: Side, staff_a: StaffMember) -> None:
    # product.manage alone adds a product and its units, but sets no price: the two keys are apart, as the owner may
    # want a worker who adds products and leaves the prices to the manager.
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.PRODUCT_MANAGE, side=foods_a, by=None)
    bag = _bag(shop_a, foods_a)
    with pytest.raises(PermissionDenied):
        _set(bag, staff_a)
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.PRICE_CHANGE, side=foods_a, by=None)
    _set(bag, staff_a)


def test_a_suspended_manager_sets_no_price(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # X2: a person suspended holds no key anywhere, so the manager suspended this morning sets no price, as their keys
    # are read afresh at each action, never kept from before.
    bag = _bag(shop_a, side_a)
    with shop_context(shop_a):
        suspend(manager, by=None, reason="Uchunguzi")
    with pytest.raises(PermissionDenied):
        _set(bag, manager)


def test_price_from_a_day_to_come_waits(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # "Bag 67,000 from the 11th": typed today, it waits, and the laptops get it early and switch on that day, offline
    # too (03 §5.8). Until then today's price counts.
    bag = _bag(shop_a, side_a)
    today = shop_today(shop_a)
    _set(bag, manager)
    _set(bag, manager, Decimal("67000"), Decimal("64000"), Decimal("62000"), day=today + dt.timedelta(days=10))
    on_the_9th = _on(bag, today + dt.timedelta(days=9))
    on_the_10th = _on(bag, today + dt.timedelta(days=10))
    assert on_the_9th is not None and on_the_10th is not None
    assert (on_the_9th.retail, on_the_10th.retail) == (RETAIL, Decimal("67000"))


def test_price_before_today_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # A price for a day gone by would say the bag cost something it never cost that day; the sales of that day kept
    # their own price anyway (T4). Today is still open, for a fix.
    bag = _bag(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _set(bag, manager, day=shop_today(shop_a) - dt.timedelta(days=1))
    assert _code(refused) == {"price.date_past"}


def test_same_day_fix_wins(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # 09:00, Baba types the bag at 6,500, a zero short. 09:05, he types 65,000 for today: the row written last counts,
    # and the slip stays in the history. Written last, not the one with the newest id: the id is made when a form opens
    # (ADR-0007), so the fix's form, opened before the slip's and saved after it, has the older id, and still wins.
    bag = _bag(shop_a, side_a)
    fix_id = uuid.uuid7()
    _set(bag, manager, Decimal("6500"), None, None)
    fix = _set(bag, manager, note="Nilikosea", price_id=fix_id)
    today = _on(bag, shop_today(shop_a))
    assert today is not None
    assert (today.pk, today.retail) == (fix.pk, RETAIL)
    with shop_context(shop_a):
        assert Price.objects.filter(selling_unit_id=bag.pk).count() == 2


def test_no_price_yet_is_none(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # A unit with no price has none, never a guessed one: the counter can't sell it until one is set. A price waiting
    # for tomorrow is no price today.
    bag = _bag(shop_a, side_a)
    today = shop_today(shop_a)
    assert _on(bag, today) is None
    _set(bag, manager, day=today + dt.timedelta(days=1))
    assert _on(bag, today) is None


def test_archived_unit_or_product_gets_no_price(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Off the counter, a price would reach no sale: bring it back first.
    bag = _bag(shop_a, side_a)
    with shop_context(shop_a):
        kilo = add_selling_unit(
            bag.product,
            unit_id=uuid.uuid7(),
            name="Kilo",
            word_one="kilo",
            word_many="kilo",
            factor=Decimal("1"),
            by=None,
        )
        change_selling_unit(
            kilo,
            version=kilo.version,
            name=kilo.name,
            word_one=kilo.word_one,
            word_many=kilo.word_many,
            is_weighed=kilo.is_weighed,
            barcode=kilo.barcode,
            status=SellingUnitStatus.ARCHIVED,
            by=None,
        )
    with pytest.raises(ValidationError) as refused:
        _set(kilo, manager, Decimal("1300"), None, None)
    assert _code(refused) == {"selling_unit.archived"}

    with shop_context(shop_a):
        product = Product.objects.get(pk=bag.product_id)
        archive_product(product, version=product.version, reason="Haiuzwi tena", by=None)
    with pytest.raises(ValidationError) as refused:
        _set(bag, manager)
    assert _code(refused) == {"product.archived"}


def test_mistakes_said_together(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # A person who typed two things wrong sees both at once, each beside its box: a day gone by, jumla above retail.
    bag = _bag(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _set(bag, manager, jumla=Decimal("66000"), day=shop_today(shop_a) - dt.timedelta(days=1))
    assert refused.value.message_dict.keys() == {"effective_from", "jumla"}


def test_prices_stay_in_one_shop(shop_a: Shop, side_a: Side, shop_b: Shop, side_b: Side, staff_b: StaffMember) -> None:
    # T1: a person of shop B on shop A's unit, or shop B's unit while shop A is open, is a bug in the calling code,
    # never a person's mistake: a server error, before anything is written.
    bag = _bag(shop_a, side_a)
    their_bag = _bag(shop_b, side_b)
    with pytest.raises(ShopMismatch):
        _set(bag, staff_b)
    with shop_context(shop_a), pytest.raises(ShopMismatch):
        set_price(their_bag, price_id=uuid.uuid7(), retail=RETAIL, effective_from=shop_today(shop_b), by=None)
    for shop in (shop_a, shop_b):
        with shop_context(shop):
            assert not Price.objects.exists()


def test_price_rows_recorded_for_the_laptops(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Each price gets a line in the shop's change log, so the laptops get today's price and the ones to come, and switch
    # on their day even offline (03 §5.8, CAT-6).
    bag = _bag(shop_a, side_a)
    first = _set(bag, manager)
    later = _set(bag, manager, Decimal("67000"), None, None, day=shop_today(shop_a) + dt.timedelta(days=10))
    with shop_context(shop_a):
        lines = list(Change.objects.filter(entity="price").order_by("seq").values_list("record_id", "op"))
    assert lines == [(first.pk, ChangeOp.UPSERT), (later.pk, ChangeOp.UPSERT)]


def _visitors_bag(shop: Shop, side: Side, visitor: StaffMember, name: str = PUMBA) -> SellingUnit:
    # A product a demo visitor added, so it names them as its adder, with its 50 kg bag, as Bidhaa mpya adds one.
    with shop_context(shop):
        product = add_product(
            shop, product_id=uuid.uuid7(), name=name, base_unit="kg", sides=[StartingSide(side)], by=visitor
        )
        return add_selling_unit(
            product,
            unit_id=uuid.uuid7(),
            name="Mfuko 50 kg",
            word_one="mfuko",
            word_many="mifuko",
            factor=Decimal("50"),
            by=visitor,
        )


def test_on_the_demo_a_seed_products_price_starts_tomorrow(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # CAT-5 (Jack: the seed's prices start from tomorrow). Every demo visitor is Meneja (OPS-3): a 10-shilling Pumba
    # from today would show to every visitor after them, on Bidhaa and on the laptops, until the morning's seed. From
    # tomorrow it still shows as coming, and the seed makes the shop again before it starts. The seed's products have
    # no adder (by=None); the refusal sits beside the day's box, and nothing is saved.
    settings.DEMO_SEED = True
    bag = _bag(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _set(bag, manager, retail=Decimal("10"), jumla=None, floor=None)
    assert refused.value.error_dict.keys() == {"effective_from"}
    assert _code(refused) == {"demo.prices_from_tomorrow"}

    tomorrow = shop_today(shop_a) + dt.timedelta(days=1)
    _set(bag, manager, day=tomorrow)
    assert _on(bag, shop_today(shop_a)) is None
    coming = _on(bag, tomorrow)
    assert coming is not None and coming.retail == RETAIL


def test_a_visitors_own_products_price_starts_today(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # A product a visitor added is theirs to try: its price may start today, as nobody else meets it on the seed's.
    settings.DEMO_SEED = True
    bag = _visitors_bag(shop_a, side_a, manager)
    _set(bag, manager)
    today = _on(bag, shop_today(shop_a))
    assert today is not None and today.retail == RETAIL


def test_the_system_sets_a_seed_products_price_from_today_on_the_demo(
    shop_a: Shop, side_a: Side, settings: Settings
) -> None:
    # The seed itself acts as the system (by=None), and prices its products from today, as the demo opens with them.
    settings.DEMO_SEED = True
    bag = _bag(shop_a, side_a)
    _set(bag, None, note="Bei ya mwanzo")
    assert _on(bag, shop_today(shop_a)) is not None


def test_on_the_demo_a_price_note_isnt_kept(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # Every reader of Historia ya bei sees a note, signed by the shared Meneja: a visitor's words would show to every
    # visitor after them, as a setting's note would (demo.no_note, SHOP-5's second review). On their own product too.
    # Both mistakes come at once, each beside its box, as the service's other mistakes do.
    settings.DEMO_SEED = True
    seeds = _bag(shop_a, side_a)
    own = _visitors_bag(shop_a, side_a, manager, name=LICK)
    with pytest.raises(ValidationError) as refused:
        _set(seeds, manager, note="Bei mpya ya msambazaji")
    assert {field: {e.code for e in errors} for field, errors in refused.value.error_dict.items()} == {
        "effective_from": {"demo.prices_from_tomorrow"},
        "note": {"demo.no_note"},
    }
    with pytest.raises(ValidationError) as refused:
        _set(own, manager, note="Bei mpya ya msambazaji")
    assert _code(refused) == {"demo.no_note"}
    with shop_context(shop_a):
        assert not Price.objects.exists()


def test_off_the_demo_a_price_starts_today_with_its_note(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # On a real shop neither rule asks anything: the seed's sign is never there (settings.DEMO_SEED is False).
    bag = _bag(shop_a, side_a)
    assert _set(bag, manager, note="Bei mpya ya msambazaji").note == "Bei mpya ya msambazaji"
