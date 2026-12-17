"""apps/catalog/tests/test_selling_unit_services.py — adding and changing a selling unit, and who may (02 §6, CAT-2).

A selling unit is part of its product: adding or changing one needs `product.manage` on every side the product is sold
on, as a change to the product itself does (Jack, CAT-1: B):

    Order writer on Vyakula only                             may?
    add "Mfuko 50 kg" to Pumba (Vyakula alone)               yes
    add a unit to the mineral lick (Dawa and Vyakula)        no    the lick's units are sold on Dawa too
    rename one of the lick's units, or make it the default   no

The first unit added is the default, the counter's first pick; making another the default moves it; the default can't
be archived. The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on
Vyakula alone, the manager (staff_a2) a Manager on every side. Each test works inside `shop_context(shop_a)`, as a visit
does (CORE-2).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from pytest_django import Settings

from apps.catalog.models import Product, SellingUnit, SellingUnitStatus
from apps.catalog.selectors import tags_of
from apps.catalog.services import (
    StartingSide,
    add_product,
    add_selling_unit,
    archive_product,
    change_product,
    change_selling_unit,
    make_default_unit,
    set_cost,
)
from apps.core.editing import VersionConflict
from apps.core.models import Change, ChangeOp
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products and units, as a shop would type them.
PUMBA = "Pumba ya mahindi"
LICK = "Chumvi ya ng'ombe"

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


def _product(shop: Shop, *sides: Side, name: str = PUMBA) -> Product:
    # A product of `shop` in kg on the sides given, added by the system, as the units are what is tried here.
    with shop_context(shop):
        return add_product(
            shop, product_id=uuid.uuid7(), name=name, base_unit="kg", sides=[StartingSide(s) for s in sides], by=None
        )


def _add(product: Product, by: StaffMember | None, name: str = "Mfuko 50 kg", factor: str = "50") -> SellingUnit:
    # A unit of `product`: a bag by default; its words are the bag's, as these tests try the rules, not the words.
    with shop_context(product.shop_id):
        return add_selling_unit(
            product,
            unit_id=uuid.uuid7(),
            name=name,
            word_one="mfuko",
            word_many="mifuko",
            factor=Decimal(factor),
            by=by,
        )


def _kilo(product: Product, by: StaffMember | None) -> SellingUnit:
    with shop_context(product.shop_id):
        return add_selling_unit(
            product,
            unit_id=uuid.uuid7(),
            name="Kilo",
            word_one="kilo",
            word_many="kilo",
            factor=Decimal("1"),
            by=by,
            is_weighed=True,
        )


def _fresh(unit: SellingUnit) -> SellingUnit:
    with shop_context(unit.shop_id):
        return SellingUnit.objects.get(pk=unit.pk)


def _change(unit: SellingUnit, by: StaffMember | None, **changes: object) -> SellingUnit:
    # change_selling_unit with the changes given, every other field as it is, from a fresh copy.
    fresh = _fresh(unit)
    fields: dict[str, object] = {
        "name": fresh.name,
        "word_one": fresh.word_one,
        "word_many": fresh.word_many,
        "is_weighed": fresh.is_weighed,
        "barcode": fresh.barcode,
        "status": fresh.status,
        **changes,
    }
    with shop_context(unit.shop_id):
        return change_selling_unit(fresh, version=fresh.version, by=by, **fields)  # type: ignore[arg-type]


def _make_default(unit: SellingUnit, by: StaffMember | None) -> SellingUnit:
    fresh = _fresh(unit)
    with shop_context(unit.shop_id):
        return make_default_unit(fresh, version=fresh.version, by=by)


def _code(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a refusal holds, filed under a field or not.
    error = refused.value
    if hasattr(error, "error_dict"):
        return {e.code for errors in error.error_dict.values() for e in errors if e.code}
    return {e.code for e in error.error_list if e.code}


def test_order_writer_on_foods_adds_a_foods_unit(shop_a: Shop, foods_a: Side, writer: StaffMember) -> None:
    # Pumba is sold on Vyakula alone, where the writer holds product.manage: its bag and its kilo are theirs to add.
    pumba = _product(shop_a, foods_a)
    bag = _add(pumba, writer)
    kilo = _kilo(pumba, writer)
    assert (bag.factor, bag.created_by_id, kilo.is_weighed) == (Decimal("50"), writer.pk, True)


def test_adding_a_unit_needs_the_code_on_every_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # The mineral lick is sold on both sides: a bag of it is sold on Dawa too, so the Vyakula writer may not add one;
    # the manager may.
    lick = _product(shop_a, side_a, foods_a, name=LICK)
    with pytest.raises(PermissionDenied):
        _add(lick, writer)
    _add(lick, manager)
    with shop_context(shop_a):
        assert SellingUnit.objects.filter(product_id=lick.pk).count() == 1


def test_changing_a_unit_needs_the_code_on_every_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Renaming the lick's bag, or making its kilo the default, changes what Dawa's counter shows too.
    lick = _product(shop_a, side_a, foods_a, name=LICK)
    bag = _add(lick, manager)
    kilo = _kilo(lick, manager)
    with pytest.raises(PermissionDenied):
        _change(bag, writer, name="Mfuko wa kilo 50")
    with pytest.raises(PermissionDenied):
        _make_default(kilo, writer)
    assert _change(bag, manager, name="Mfuko wa kilo 50").name == "Mfuko wa kilo 50"
    assert _make_default(kilo, manager).is_default


def test_system_adds_with_no_key(shop_a: Shop, side_a: Side) -> None:
    # by=None is the system or the superuser, as the demo seed sets a shop up: nobody's key is asked.
    pumba = _product(shop_a, side_a)
    assert _add(pumba, None).created_by_id is None


def test_first_unit_is_the_default(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The counter always has a first pick: the first unit added. The next ones wait to be chosen.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    assert (bag.is_default, kilo.is_default) == (True, False)


def test_making_another_unit_the_default_moves_it(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Most customers buy pumba by the kilo: the kilo becomes the first pick, and the bag stops being it, in one action.
    # Making the default the default again changes nothing.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    _make_default(kilo, manager)
    assert (_fresh(bag).is_default, _fresh(kilo).is_default) == (False, True)

    version = _fresh(kilo).version
    _make_default(kilo, manager)
    assert _fresh(kilo).version == version


def test_default_unit_cannot_be_archived(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The default is on the counter: archiving it would leave the counter with no first pick. Make another the default
    # first; then the old one may go, with no reason asked (Jack: B, as a side switched off), and come back.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    with pytest.raises(ValidationError) as refused:
        _change(bag, manager, status=SellingUnitStatus.ARCHIVED)
    assert _code(refused) == {"selling_unit.default_archived"}

    _make_default(kilo, manager)
    assert _change(bag, manager, status=SellingUnitStatus.ARCHIVED).status == SellingUnitStatus.ARCHIVED
    assert _change(bag, manager, status=SellingUnitStatus.ACTIVE).status == SellingUnitStatus.ACTIVE


def test_archived_unit_cannot_be_the_default(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # An archived unit is off the counter: bring it back first. The default stays where it was.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    _change(kilo, manager, status=SellingUnitStatus.ARCHIVED)
    with pytest.raises(ValidationError) as refused:
        _make_default(kilo, manager)
    assert _code(refused) == {"selling_unit.archived"}
    assert _fresh(bag).is_default


def test_a_size_typed_wrong_is_added_again(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # P1: the bag was saved as 5 kg. Its size can't be changed (change_selling_unit takes none): the right bag is added,
    # made the default, and the wrong one archived; its name is free again for the right one.
    pumba = _product(shop_a, side_a)
    wrong = _add(pumba, manager, name="Mfuko", factor="5")
    right = _add(pumba, manager, name="Mfuko 50 kg")
    _make_default(right, manager)
    _change(wrong, manager, status=SellingUnitStatus.ARCHIVED)
    assert _change(right, manager, name="Mfuko").factor == Decimal("50")


def test_bringing_back_a_unit_whose_name_is_taken_is_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The bag saved as 5 kg was archived and added again, right, under its name. Bringing the wrong one back would put
    # two "Mfuko 50 kg" on the counter: refused, and the right one stays alone.
    pumba = _product(shop_a, side_a)
    _kilo(pumba, manager)
    wrong = _add(pumba, manager, factor="5")
    _change(wrong, manager, status=SellingUnitStatus.ARCHIVED)
    _add(pumba, manager)
    with pytest.raises(ValidationError) as refused:
        _change(wrong, manager, status=SellingUnitStatus.ACTIVE)
    assert _code(refused) == {"selling_unit.name_taken"}
    assert _fresh(wrong).status == SellingUnitStatus.ARCHIVED


def test_archived_product_gets_no_unit(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # An archived product is off every list: a unit added or changed there would reach no counter. Bring it back first.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    with shop_context(shop_a):
        fresh = Product.objects.get(pk=pumba.pk)
        archive_product(fresh, version=fresh.version, reason="Haiuzwi tena", by=manager)
    actions: list[Callable[[], SellingUnit]] = [
        lambda: _add(pumba, manager, name="Mfuko 25 kg", factor="25"),
        lambda: _change(bag, manager, name="Mfuko wa kilo 50"),
        lambda: _make_default(kilo, manager),
    ]
    for action in actions:
        with pytest.raises(ValidationError) as refused:
            action()
        assert _code(refused) == {"product.archived"}


def test_who_may_is_asked_before_anything_else(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Someone without the key learns nothing about the product, not even that it is archived.
    lick = _product(shop_a, side_a, foods_a, name=LICK)
    with shop_context(shop_a):
        fresh = Product.objects.get(pk=lick.pk)
        archive_product(fresh, version=fresh.version, reason="Haiuzwi tena", by=manager)
    with pytest.raises(PermissionDenied):
        _add(lick, writer)


def test_a_stale_copy_is_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Two people change the bag at once: the second read it before the first saved, so theirs is refused (409), never
    # written over the first's (02 §1).
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    _change(bag, manager, name="Mfuko wa kilo 50")
    with shop_context(shop_a), pytest.raises(VersionConflict):
        change_selling_unit(
            bag,
            version=1,
            name="Gunia",
            word_one="gunia",
            word_many="magunia",
            is_weighed=False,
            barcode="",
            status=SellingUnitStatus.ACTIVE,
            by=manager,
        )


def _count_in(product: Product, unit: str, by: StaffMember | None) -> Product:
    # change_product with only the base unit new: every other field, and the tags, as they are.
    with shop_context(product.shop_id):
        fresh = Product.objects.get(pk=product.pk)
        return change_product(
            fresh,
            version=fresh.version,
            name=fresh.name,
            other_names=fresh.other_names,
            base_unit=unit,
            barcodes=fresh.barcodes,
            tracks_batches=fresh.tracks_batches,
            prescription_only=fresh.prescription_only,
            tags=tags_of(fresh),
            by=by,
        )


def test_base_unit_fixed_once_a_unit_or_buying_price_counts_in_it(
    shop_a: Shop, side_a: Side, manager: StaffMember
) -> None:
    # Pumba is counted in kg: "Mfuko 50 kg" is 50 of them, and its buying price is per kg. Switched to litres, the bag
    # would silently be 50 L and the buying price a price per litre (Jack: A, CAT-2's review). So once a selling unit
    # (archived ones too, whose prices still say "per bag of 50 kg") or a buying price counts in it, the base unit
    # stays. A product with neither may still change it, and the same unit sent again is no change.
    pumba = _product(shop_a, side_a)
    salt = _product(shop_a, side_a, name=LICK)
    fresh = _product(shop_a, side_a, name="Dawa ya minyoo")
    _add(pumba, manager)
    with shop_context(shop_a):
        set_cost(salt, cost_id=uuid.uuid7(), cost=Decimal("800"), effective_from=shop_today(shop_a), by=manager)
    for counted in (pumba, salt):
        with pytest.raises(ValidationError) as refused:
            _count_in(counted, "L", manager)
        assert refused.value.message_dict.keys() == {"base_unit"}
        assert _code(refused) == {"product.base_unit_fixed"}
        assert _count_in(counted, "kg", manager).base_unit_id == "kg"
    assert _count_in(fresh, "L", manager).base_unit_id == "L"


def test_a_stale_make_default_is_refused_before_anything_moves(
    shop_a: Shop, side_a: Side, manager: StaffMember
) -> None:
    # The manager read the kilo, then someone renamed it. Their "make it the default" is refused (409) before anything
    # is written: the bag stays the default. A stale copy of the unit that is the default already is refused too, as
    # the docstring says, not passed over as "nothing to do".
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    stale_kilo, stale_bag = _fresh(kilo), _fresh(bag)
    _change(kilo, manager, name="Kilo moja")
    _change(bag, manager, name="Mfuko wa kilo 50")
    with shop_context(shop_a):
        with pytest.raises(VersionConflict):
            make_default_unit(stale_kilo, version=stale_kilo.version, by=manager)
        with pytest.raises(VersionConflict):
            make_default_unit(stale_bag, version=stale_bag.version, by=manager)
    assert (_fresh(bag).is_default, _fresh(kilo).is_default) == (True, False)


def test_units_stay_in_one_shop(
    shop_a: Shop, side_a: Side, shop_b: Shop, side_b: Side, staff_b: StaffMember, manager: StaffMember
) -> None:
    # T1: a person of shop B on shop A's unit, or shop B's product or unit while shop A is open, is a bug in the calling
    # code, never a person's mistake: a server error, before anything is read or written, whichever action it is.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    with pytest.raises(ShopMismatch):
        _add(pumba, staff_b)
    with pytest.raises(ShopMismatch):
        _change(bag, staff_b, name="Gunia")
    with pytest.raises(ShopMismatch):
        _make_default(kilo, staff_b)

    theirs = _product(shop_b, side_b)
    their_bag = _add(theirs, None)
    with shop_context(shop_a):
        with pytest.raises(ShopMismatch):
            add_selling_unit(
                theirs,
                unit_id=uuid.uuid7(),
                name="Kilo",
                word_one="kilo",
                word_many="kilo",
                factor=Decimal("1"),
                by=None,
            )
        with pytest.raises(ShopMismatch):
            change_selling_unit(
                their_bag,
                version=their_bag.version,
                name="Gunia",
                word_one="gunia",
                word_many="magunia",
                is_weighed=False,
                barcode="",
                status=SellingUnitStatus.ACTIVE,
                by=None,
            )
        with pytest.raises(ShopMismatch):
            make_default_unit(their_bag, version=their_bag.version, by=None)
        assert {unit.pk: unit.name for unit in SellingUnit.objects.all()} == {bag.pk: "Mfuko 50 kg", kilo.pk: "Kilo"}
    assert _fresh(their_bag).name == "Mfuko 50 kg"


def test_unit_saves_recorded_for_the_laptops(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Each saved unit gets a line in the shop's change log, so the laptops' copy (CAT-6) gets every change from the
    # first: the old default switched off too, as the counter must stop showing it first.
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, manager)
    kilo = _kilo(pumba, manager)
    _change(bag, manager, name="Mfuko wa kilo 50")
    _make_default(kilo, manager)

    with shop_context(shop_a):
        lines = list(Change.objects.filter(entity="selling_unit").order_by("seq").values_list("record_id", "op"))
    assert lines == [
        (bag.pk, ChangeOp.UPSERT),
        (kilo.pk, ChangeOp.UPSERT),
        (bag.pk, ChangeOp.UPSERT),
        (bag.pk, ChangeOp.UPSERT),
        (kilo.pk, ChangeOp.UPSERT),
    ]


def test_on_the_demo_the_seeds_vipimo_stay_as_made(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # CAT-11 (demo.products_fixed, Jack, CAT-9: A): a visitor, Meneja on every side, who added a kipimo to the seed's
    # Pumba, renamed its bag or moved its first pick would spoil it for every other visitor until the morning's seed.
    # The seed's products have no adder (by=None); each refusal leaves the units as they were.
    settings.DEMO_SEED = True
    pumba = _product(shop_a, side_a)
    bag = _add(pumba, None)
    kilo = _kilo(pumba, None)

    acts: list[Callable[[], SellingUnit]] = [
        lambda: _add(pumba, manager, name="Ndoo 20 kg", factor="20"),
        lambda: _change(bag, manager, name="xxx"),
        lambda: _make_default(kilo, manager),
    ]
    for act in acts:
        with pytest.raises(ValidationError) as refused:
            act()
        assert _code(refused) == {"demo.products_fixed"}

    with shop_context(shop_a):
        assert SellingUnit.objects.filter(product=pumba).count() == 2
        assert (_fresh(bag).version, _fresh(bag).is_default, _fresh(kilo).version) == (1, True, 1)


def test_a_visitors_own_products_vipimo_change_on_the_demo(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # A product a visitor added names Meneja as its adder: trying its vipimo is the point of the demo.
    settings.DEMO_SEED = True
    with shop_context(shop_a):
        own = add_product(
            shop_a, product_id=uuid.uuid7(), name=PUMBA, base_unit="kg", sides=[StartingSide(side_a)], by=manager
        )
    bag = _add(own, manager)
    kilo = _kilo(own, manager)

    assert _change(bag, manager, name="Mfuko mkubwa").name == "Mfuko mkubwa"
    assert _make_default(kilo, manager).is_default
