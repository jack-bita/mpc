"""apps/catalog/tests/test_adding_a_kipimo.py — + Ongeza kipimo's one Hifadhi (CAT-11): one more kipimo for a product
already on the shelves, with today's price, saved together or not at all (add_unit_with_price).

Pumba ya mahindi is sold by the bag of 50 kg; most customers buy by the kilo, so Meneja adds "Kilo" at 700, weighed.
Adding asks product.manage and price.change on every side Pumba is sold on (02 §6; Jack, CAT-1: B), as the kilo and
its price are sold on each of them.

The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on Vyakula alone, the
manager (staff_a2) a Manager on every side. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import NON_FIELD_ERRORS, PermissionDenied, ValidationError

from apps.catalog.models import Price, Product, SellingUnit
from apps.catalog.selectors import price_on
from apps.catalog.services import (
    NewUnit,
    StartingSide,
    add_product_with_units,
    add_unit_with_price,
    archive_product,
)
from apps.core.models import Change
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people.models import StaffMember
from apps.people.services import grant_permission
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products and prices, as a shop would type them.
PUMBA = "Pumba ya mahindi"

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


def _new(**changes: object) -> NewUnit:
    # The kipimo a unit's form names: a bag by default, as CAT-4's form sends one.
    fields: dict[str, object] = {
        "unit_id": uuid.uuid7(),
        "price_id": uuid.uuid7(),
        "name": "Mfuko 50 kg",
        "word_one": "mfuko",
        "word_many": "mifuko",
        "factor": Decimal("50"),
        "retail": Decimal("35000"),
        **changes,
    }
    return NewUnit(**fields)  # type: ignore[arg-type]


def _kilo(**changes: object) -> NewUnit:
    # The kilo Meneja adds: weighed, 700 retail, no jumla, no bargaining.
    return _new(
        **{"name": "Kilo", "word_one": "kilo", "word_many": "kilo", "factor": Decimal("1"), "retail": Decimal("700")}
        | {"is_weighed": True}
        | changes
    )


def _pumba(shop: Shop, *sides: Side) -> Product:
    # Pumba on the sides given, with its bag at 35,000, added by the system, as the kilo is what is tried here.
    with shop_context(shop):
        return add_product_with_units(
            shop,
            product_id=uuid.uuid7(),
            name=PUMBA,
            base_unit="kg",
            sides=[StartingSide(side) for side in sides],
            units=[_new()],
            by=None,
        )


def _add(product: Product, new: NewUnit, by: StaffMember | None) -> SellingUnit:
    with shop_context(product.shop_id):
        return add_unit_with_price(Product.objects.get(pk=product.pk), new, by=by)


def _fields(refused: pytest.ExceptionInfo[ValidationError]) -> dict[str, list[str]]:
    # Each box's codes, by the box's name, as the route sends them to the Sheet.
    return {name: [error.code or "" for error in errors] for name, errors in refused.value.error_dict.items()}


def _units(product: Product) -> list[str]:
    with shop_context(product.shop_id):
        return list(SellingUnit.objects.filter(product=product).order_by("id").values_list("name", flat=True))


def test_meneja_adds_a_kilo_with_todays_price(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # The kilo comes after the bag, so it is not the counter's first pick until someone makes it so (Fanya cha kwanza);
    # its price starts on the shop's today, as the Sheet's prices do.
    pumba = _pumba(shop_a, foods_a)

    kilo = _add(pumba, _kilo(), manager)

    with shop_context(shop_a):
        today = shop_today(shop_a)
        price = price_on(kilo, today)
        assert (kilo.name, kilo.factor, kilo.is_weighed, kilo.is_default) == ("Kilo", Decimal("1"), True, False)
        assert price is not None
        assert (price.retail, price.jumla, price.floor, price.effective_from) == (Decimal("700"), None, None, today)
        assert (kilo.created_by_id, price.created_by_id) == (manager.pk, manager.pk)


def test_a_price_mistake_saves_no_kipimo(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # A floor above the retail: the price is refused beside its box, and the kilo goes back with it, so no kipimo with
    # no price reaches a counter.
    pumba = _pumba(shop_a, foods_a)
    kilo = _kilo(floor=Decimal("800"))

    with pytest.raises(ValidationError) as refused:
        _add(pumba, kilo, manager)

    assert _fields(refused) == {"floor": ["price.floor_above_retail"]}
    assert _units(pumba) == ["Mfuko 50 kg"]
    # Nor a line for the laptops naming the kilo that went back (SYNC-1): its savepoint took its change with it.
    with shop_context(shop_a):
        assert not Change.objects.filter(record_id=kilo.unit_id).exists()


def test_a_refusal_of_no_box_stays_the_whole_requests(
    shop_a: Shop, foods_a: Side, manager: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No rule of a kipimo or a price refuses the whole row today; one that comes is said for the whole request, never
    # beside the name, which it isn't about (CAT-11's review). A price service that refuses so stands in for it here.
    def refuses_the_whole_row(*args: object, **kwargs: object) -> None:
        raise ValidationError("Not today.", code="price.closed")

    pumba = _pumba(shop_a, foods_a)
    monkeypatch.setattr("apps.catalog.services.set_price", refuses_the_whole_row)

    with pytest.raises(ValidationError) as refused:
        _add(pumba, _kilo(), manager)

    assert _fields(refused) == {NON_FIELD_ERRORS: ["price.closed"]}
    assert _units(pumba) == ["Mfuko 50 kg"]


def test_a_stopped_product_takes_no_kipimo(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # Refused for the whole request, before any box is tried, never as the name's fault (CAT-11's review).
    pumba = _pumba(shop_a, foods_a)
    with shop_context(shop_a):
        archive_product(pumba, version=pumba.version, reason="Msambazaji ameacha", by=None)

    with pytest.raises(ValidationError) as refused:
        _add(pumba, _kilo(), manager)

    assert (refused.value.code, hasattr(refused.value, "error_dict")) == ("product.archived", False)
    assert _units(pumba) == ["Mfuko 50 kg"]


def test_a_kipimos_own_mistakes_come_beside_their_boxes(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # A blank word and a size of 0 are said together; a name the bag already has is said beside the name, as the
    # table's rule answers for the whole row. The price isn't tried until the kipimo is right.
    pumba = _pumba(shop_a, foods_a)

    with pytest.raises(ValidationError) as blank:
        _add(pumba, _kilo(word_many=" ", factor=Decimal("0"), floor=Decimal("800")), manager)
    with pytest.raises(ValidationError) as taken:
        _add(pumba, _new(), manager)

    assert _fields(blank) == {"word_many": ["selling_unit.word_blank"], "factor": ["selling_unit.factor_invalid"]}
    assert _fields(taken) == {"name": ["selling_unit.name_taken"]}
    assert _units(pumba) == ["Mfuko 50 kg"]


def test_an_id_taken_is_said_beside_its_own_box(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # The client's ids (ADR-0007): the kipimo's taken by the bag is said under `id`, the price's under `price_id`, so
    # the Sheet can tell which to make again.
    pumba = _pumba(shop_a, foods_a)
    with shop_context(shop_a):
        bag = SellingUnit.objects.get(product=pumba)
        bags_price = Price.objects.get(selling_unit=bag)

    with pytest.raises(ValidationError) as unit_id:
        _add(pumba, _kilo(unit_id=bag.pk), manager)
    with pytest.raises(ValidationError) as price_id:
        _add(pumba, _kilo(price_id=bags_price.pk), manager)

    assert _fields(unit_id) == {"id": ["id.taken"]}
    assert _fields(price_id) == {"price_id": ["id.taken"]}
    assert _units(pumba) == ["Mfuko 50 kg"]


def test_adding_asks_price_change_too_before_anything(shop_a: Shop, foods_a: Side, staff_a: StaffMember) -> None:
    # The Sheet types a price, so someone who may change products and not prices is refused the whole Sheet, before
    # anything is checked: not even that the name is blank. No template gives one key without the other today, so the
    # key is given alone, as an owner could.
    pumba = _pumba(shop_a, foods_a)
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.PRODUCT_MANAGE, side=foods_a, by=None)

    with pytest.raises(PermissionDenied):
        _add(pumba, _kilo(name=""), staff_a)
    assert _units(pumba) == ["Mfuko 50 kg"]


def test_order_writer_on_foods_adds_a_kipimo_only_to_a_foods_product(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember
) -> None:
    # The kilo is sold on every side its product is: the writer holds both keys on Vyakula alone, so adds Pumba's
    # kilo, and not the kilo of a Pumba Dawa sells too.
    on_foods = _pumba(shop_a, foods_a)
    with shop_context(shop_a):
        lick = add_product_with_units(
            shop_a,
            product_id=uuid.uuid7(),
            name="Chumvi ya ng'ombe",
            base_unit="kg",
            sides=[StartingSide(side_a), StartingSide(foods_a)],
            units=[_new(name="Kipande", word_one="kipande", word_many="vipande", factor=Decimal("2"))],
            by=None,
        )

    assert _add(on_foods, _kilo(), writer).name == "Kilo"
    with pytest.raises(PermissionDenied):
        _add(lick, _kilo(), writer)
    assert _units(lick) == ["Kipande"]


def test_a_person_of_another_shop_is_a_bug(shop_a: Shop, foods_a: Side, staff_b: StaffMember) -> None:
    # T1: the calling code handed in someone of shop B, never a person's mistake: said loudly.
    pumba = _pumba(shop_a, foods_a)

    with pytest.raises(ShopMismatch):
        _add(pumba, _kilo(), staff_b)


def test_the_kipimo_and_its_price_are_recorded_for_the_laptops(
    shop_a: Shop, foods_a: Side, manager: StaffMember
) -> None:
    # Both rows reach the counters at their next pull (SYNC-1): the kilo with no price would sell at nothing.
    pumba = _pumba(shop_a, foods_a)

    kilo = _add(pumba, _kilo(), manager)

    with shop_context(shop_a):
        price = Price.objects.get(selling_unit=kilo)
        rows = set(Change.objects.values_list("record_id", flat=True))
        assert {kilo.pk, price.pk} <= rows
