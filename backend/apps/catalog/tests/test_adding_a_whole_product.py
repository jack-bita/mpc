"""apps/catalog/tests/test_adding_a_whole_product.py — Bidhaa mpya's one Hifadhi (CAT-4): a product with its sides, its
tags and each kipimo with today's price, saved all together or not at all (add_product_with_units).

Pumba ya mahindi, as the form sends it: Vyakula, in kg, tagged Ng'ombe, sold as "Mfuko 50 kg" at 65,000 (jumla 62,000,
floor 60,000: E2) and "Kilo" at 1,400, weighed (E1). Adding asks product.manage and price.change on every side it starts
on (02 §6; Jack, CAT-1: B), so an Order writer on Vyakula alone adds a Vyakula product, and not one on Dawa.

The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on Vyakula alone, the
manager (staff_a2) a Manager on every side. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from apps.catalog.models import Price, Product, ProductSide, ProductTag, SellingUnit, Tag, TagGroup
from apps.catalog.selectors import price_on, tags_of
from apps.catalog.services import NewUnit, StartingSide, add_product_with_units, add_tag
from apps.core.models import Change
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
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


@pytest.fixture
def ngombe(shop_a: Shop) -> Tag:
    with shop_context(shop_a):
        return add_tag(shop_a, tag_id=uuid.uuid7(), group=TagGroup.ANIMAL, name="Ng'ombe", by=None)


def _bag(**changes: object) -> NewUnit:
    # E2's bag, as the form's first kipimo sends it.
    fields: dict[str, object] = {
        "unit_id": uuid.uuid7(),
        "price_id": uuid.uuid7(),
        "name": "Mfuko 50 kg",
        "word_one": "mfuko",
        "word_many": "mifuko",
        "factor": Decimal("50"),
        "retail": Decimal("65000"),
        "jumla": Decimal("62000"),
        "floor": Decimal("60000"),
        **changes,
    }
    return NewUnit(**fields)  # type: ignore[arg-type]


def _kilo(**changes: object) -> NewUnit:
    # E1's kilo, weighed, with a retail price alone: no jumla, no bargaining.
    fields: dict[str, object] = {
        "unit_id": uuid.uuid7(),
        "price_id": uuid.uuid7(),
        "name": "Kilo",
        "word_one": "kilo",
        "word_many": "kilo",
        "factor": Decimal("1"),
        "retail": Decimal("1400"),
        "is_weighed": True,
        **changes,
    }
    return NewUnit(**fields)  # type: ignore[arg-type]


def _add(
    shop: Shop,
    by: StaffMember | None,
    sides: list[Side],
    units: list[NewUnit],
    *,
    name: str = PUMBA,
    tags: tuple[Tag, ...] = (),
) -> Product:
    with shop_context(shop):
        return add_product_with_units(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side) for side in sides],
            units=units,
            by=by,
            tags=tags,
            other_names=("pumba", "bran"),
        )


def _fields(refused: pytest.ExceptionInfo[ValidationError]) -> dict[str, list[str]]:
    # Each box's codes, by the box's name, as the route sends them to the form.
    return {name: [error.code or "" for error in errors] for name, errors in refused.value.error_dict.items()}


def _nothing_saved(shop: Shop) -> bool:
    # Not the product, its sides, its tags, its units nor their prices: the whole form went back.
    with shop_context(shop):
        return not any(model.objects.exists() for model in (Product, ProductSide, ProductTag, SellingUnit, Price))


def test_e1_pumba_added_with_its_bag_and_kilo(shop_a: Shop, foods_a: Side, manager: StaffMember, ngombe: Tag) -> None:
    # One Hifadhi: the product, its side and its tag, and each kipimo with its price from the shop's today.
    pumba = _add(shop_a, manager, [foods_a], [_bag(), _kilo()], tags=(ngombe,))

    with shop_context(shop_a):
        today = shop_today(shop_a)
        assert pumba.other_names == ["pumba", "bran"]
        assert list(ProductSide.objects.filter(product=pumba).values_list("side_id", flat=True)) == [foods_a.pk]
        assert tags_of(pumba) == [ngombe]
        bag, kilo = SellingUnit.objects.filter(product=pumba).order_by("-factor")
        # The first kipimo is the default, the counter's first pick (CAT-2).
        assert (bag.name, bag.word_one, bag.word_many, bag.factor, bag.is_default) == (
            "Mfuko 50 kg",
            "mfuko",
            "mifuko",
            Decimal("50"),
            True,
        )
        assert (kilo.is_weighed, kilo.is_default) == (True, False)
        bag_price, kilo_price = price_on(bag, today), price_on(kilo, today)
        assert bag_price is not None and kilo_price is not None
        # E2's three amounts, from today, and who set them kept on the row.
        assert (bag_price.retail, bag_price.jumla, bag_price.floor) == (Decimal(65000), Decimal(62000), Decimal(60000))
        assert (bag_price.effective_from, bag_price.created_by_id) == (today, manager.pk)
        assert (kilo_price.retail, kilo_price.jumla, kilo_price.floor) == (Decimal(1400), None, None)


def test_the_ids_are_the_forms(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # The client's ids (ADR-0007), so the route can tell the same form sent again: the product's, each kipimo's and
    # each price's.
    bag = _bag()
    _add(shop_a, manager, [foods_a], [bag])

    with shop_context(shop_a):
        assert SellingUnit.objects.get(pk=bag.unit_id).name == "Mfuko 50 kg"
        assert Price.objects.get(pk=bag.price_id).selling_unit_id == bag.unit_id


def test_order_writer_on_foods_adds_a_foods_product_and_its_prices(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember
) -> None:
    # Products and prices both, on Vyakula alone (PPL-3's template): a Vyakula product, yes; one on Dawa, or on both,
    # no, and nothing of it is kept.
    _add(shop_a, writer, [foods_a], [_bag()])

    for sides in ([side_a], [side_a, foods_a]):
        with pytest.raises(PermissionDenied):
            _add(shop_a, writer, sides, [_bag()], name="Mashudu")
    with shop_context(shop_a):
        assert list(Product.objects.values_list("name", flat=True)) == [PUMBA]


def test_adding_asks_price_change_too_before_anything(shop_a: Shop, foods_a: Side, staff_a: StaffMember) -> None:
    # The form types prices, so someone who may add products but not set prices is refused the whole form, before
    # anything is checked: not even that the name is blank. No template gives one key without the other today, so the
    # key is given alone, as an owner could.
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.PRODUCT_MANAGE, side=foods_a, by=None)

    with pytest.raises(PermissionDenied):
        _add(shop_a, staff_a, [foods_a], [_bag()], name="")
    assert _nothing_saved(shop_a)


def test_a_mistake_in_the_second_kipimo_saves_nothing(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # A size of 0 on the kilo: nothing is kept, not even the product and its bag, so a half-saved Pumba never reaches
    # a counter. The mistake is said beside the kilo's own box, counted from 0, as the route's fields are.
    with pytest.raises(ValidationError) as refused:
        _add(shop_a, manager, [foods_a], [_bag(), _kilo(factor=Decimal("0"))])

    assert _fields(refused) == {"units.1.factor": ["selling_unit.factor_invalid"]}
    assert _nothing_saved(shop_a)


def test_each_kipimos_mistakes_said_together(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # The bag's jumla above its retail, and the kilo's word blank: both said at once, each beside its own box, so the
    # form is mended in one go.
    with pytest.raises(ValidationError) as refused:
        _add(
            shop_a,
            manager,
            [foods_a],
            [_bag(jumla=Decimal("70000"), floor=None), _kilo(word_many=" ")],
        )

    assert _fields(refused) == {
        "units.0.jumla": ["price.jumla_above_retail"],
        "units.1.word_many": ["selling_unit.word_blank"],
    }
    assert _nothing_saved(shop_a)


def test_two_kipimo_of_one_name_said_beside_the_second(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # "Kilo" typed twice: the table refuses the second for the whole row (selling_unit.name_taken), which the form
    # shows beside that kipimo's name.
    with pytest.raises(ValidationError) as refused:
        _add(shop_a, manager, [foods_a], [_kilo(), _kilo(retail=Decimal("1500"))])

    assert _fields(refused) == {"units.1.name": ["selling_unit.name_taken"]}
    assert _nothing_saved(shop_a)


def test_the_products_own_mistakes_stay_beside_their_boxes(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # A blank name is the product's, as add_product says it.
    with pytest.raises(ValidationError) as refused:
        _add(shop_a, manager, [foods_a], [_bag()], name=" ")

    assert _fields(refused) == {"name": ["product.name_blank"]}
    assert _nothing_saved(shop_a)


def test_a_product_needs_a_kipimo(shop_a: Shop, foods_a: Side, manager: StaffMember) -> None:
    # With no way of selling it, a counter could find it and never sell it: one kipimo at least.
    with pytest.raises(ValidationError) as refused:
        _add(shop_a, manager, [foods_a], [])

    assert _fields(refused) == {"units": ["product.unit_required"]}
    assert _nothing_saved(shop_a)


def test_every_row_is_recorded_for_the_laptops(shop_a: Shop, foods_a: Side, manager: StaffMember, ngombe: Tag) -> None:
    # Each saved row gets its line in the shop's change log, as each service it calls writes it (CAT-1, CAT-2), so the
    # laptops' copy (CAT-6) gets the whole product.
    _add(shop_a, manager, [foods_a], [_bag(), _kilo()], tags=(ngombe,))

    with shop_context(shop_a):
        entities = ["product", "product_side", "product_tag", "selling_unit", "price"]
        lines = list(Change.objects.filter(entity__in=entities).order_by("seq").values_list("entity", flat=True))
    assert lines == ["product", "product_side", "product_tag", "selling_unit", "price", "selling_unit", "price"]
