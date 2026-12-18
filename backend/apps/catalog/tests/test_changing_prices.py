"""apps/catalog/tests/test_changing_prices.py — Badilisha bei's one Hifadhi (CAT-5): new prices for a product's vipimo
from one day, saved together or not at all (change_prices).

The supplier raises pumba. On Friday Meneja sets the bag at 68,000 (jumla 65,000, floor 63,000) and the kilo at 1,450
from Monday: until Monday the counter sells at 65,000 and 1,400, then the new prices start by themselves. One start day
for every kipimo, so the bag and the kilo never disagree on any day. Changing asks price.change on every side Pumba is
sold on (02 §6; Jack, CAT-1: B), as one price serves every side (spec §6).

The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on Vyakula alone, the
manager (staff_a2) a Manager on every side. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from pytest_django import Settings

from apps.catalog.models import Price, Product, SellingUnit, SellingUnitStatus
from apps.catalog.selectors import price_on
from apps.catalog.services import (
    NewPrice,
    NewUnit,
    StartingSide,
    add_product_with_units,
    archive_product,
    change_prices,
    change_selling_unit,
    make_default_unit,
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

# Fake data only (rule 10): made-up products and prices, as a shop would type them. E2's bag, and a kilo.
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


def _pumba(shop: Shop, *sides: Side, name: str = PUMBA) -> tuple[Product, SellingUnit, SellingUnit]:
    # Pumba on the sides given, added by the system: the bag at 65,000 (jumla 62,000, floor 60,000) and the kilo at
    # 1,400, both from today. Returns the product, its bag and its kilo.
    bag = NewUnit(
        unit_id=uuid.uuid7(),
        price_id=uuid.uuid7(),
        name="Mfuko 50 kg",
        word_one="mfuko",
        word_many="mifuko",
        factor=Decimal("50"),
        retail=Decimal("65000"),
        jumla=Decimal("62000"),
        floor=Decimal("60000"),
    )
    kilo = NewUnit(
        unit_id=uuid.uuid7(),
        price_id=uuid.uuid7(),
        name="Kilo",
        word_one="kilo",
        word_many="kilo",
        factor=Decimal("1"),
        retail=Decimal("1400"),
        is_weighed=True,
    )
    with shop_context(shop):
        product = add_product_with_units(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side) for side in sides],
            units=[bag, kilo],
            by=None,
        )
        return product, SellingUnit.objects.get(pk=bag.unit_id), SellingUnit.objects.get(pk=kilo.unit_id)


def _new(unit: SellingUnit, retail: str, jumla: str | None = None, floor: str | None = None) -> NewPrice:
    # One kipimo's row of the Sheet, with a new id made now, as the Sheet makes its ids when it opens (ADR-0007).
    return NewPrice(
        unit_id=unit.pk,
        price_id=uuid.uuid7(),
        retail=Decimal(retail),
        jumla=None if jumla is None else Decimal(jumla),
        floor=None if floor is None else Decimal(floor),
    )


def _monday(shop: Shop) -> dt.date:
    # "From Monday": a day to come, three days after the shop's today.
    return shop_today(shop) + dt.timedelta(days=3)


def _change(
    product: Product, prices: list[NewPrice], by: StaffMember | None, day: dt.date | None = None, note: str = ""
) -> list[Price]:
    with shop_context(product.shop_id):
        return change_prices(
            Product.objects.get(pk=product.pk),
            effective_from=day or _monday(Shop.objects.get(pk=product.shop_id)),
            prices=prices,
            note=note,
            by=by,
        )


def _retail(unit: SellingUnit, day: dt.date) -> Decimal | None:
    with shop_context(unit.shop_id):
        price = price_on(unit, day)
    return None if price is None else price.retail


def _fields(refused: pytest.ExceptionInfo[ValidationError]) -> dict[str, list[str]]:
    # Each box's codes, by the box's name, as the route sends them to the Sheet.
    return {name: [error.code or "" for error in errors] for name, errors in refused.value.error_dict.items()}


def _price_count(shop: Shop) -> int:
    with shop_context(shop):
        return Price.objects.count()


def test_meneja_sets_the_bag_and_the_kilo_from_monday(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # One Hifadhi, two new rows from Monday, the note on each: until Monday the old prices count, then the new ones.
    product, bag, kilo = _pumba(shop_a, side_a)
    monday = _monday(shop_a)
    rows = _change(
        product,
        [_new(bag, "68000", "65000", "63000"), _new(kilo, "1450")],
        manager,
        note="Bei mpya ya msambazaji",
    )

    assert [(row.selling_unit_id, row.retail, row.effective_from) for row in rows] == [
        (bag.pk, Decimal("68000"), monday),
        (kilo.pk, Decimal("1450"), monday),
    ]
    assert {(row.note, row.created_by_id) for row in rows} == {("Bei mpya ya msambazaji", manager.pk)}
    sunday = monday - dt.timedelta(days=1)
    assert (_retail(bag, sunday), _retail(kilo, sunday)) == (Decimal("65000"), Decimal("1400"))
    assert (_retail(bag, monday), _retail(kilo, monday)) == (Decimal("68000"), Decimal("1450"))


def test_one_kipimo_alone_leaves_the_other_as_it_was(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The Sheet sends only the vipimo whose boxes changed: the kilo alone gets a row, the bag keeps its price.
    product, bag, kilo = _pumba(shop_a, side_a)
    _change(product, [_new(kilo, "1450")], manager)
    monday = _monday(shop_a)
    assert (_retail(bag, monday), _retail(kilo, monday)) == (Decimal("65000"), Decimal("1450"))


def test_a_price_from_today_counts_at_once(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Today is still open: a price from today is written last on its day, so it counts from now (03 §9).
    product, bag, _ = _pumba(shop_a, side_a)
    _change(product, [_new(bag, "66000")], manager, day=shop_today(shop_a))
    assert _retail(bag, shop_today(shop_a)) == Decimal("66000")


def test_a_coming_price_is_taken_back_by_one_more_for_its_day(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The supplier changes his mind: Meneja sets the bag back at 65,000 for Monday. The row written last counts on its
    # day; the first stays in the history, never deleted (rule 2).
    product, bag, _ = _pumba(shop_a, side_a)
    _change(product, [_new(bag, "68000")], manager)
    _change(product, [_new(bag, "65000", "62000", "60000")], manager)
    assert _retail(bag, _monday(shop_a)) == Decimal("65000")
    assert _price_count(shop_a) == 4  # the bag's and the kilo's first, the raise, and its taking back


def test_a_mistake_in_the_kilo_saves_no_bag(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Every price or none: a bag at 68,000 from Monday with the kilo at 1,400 would make the bag dearer than 50 kilos
    # nobody meant. Each kipimo's mistake sits beside its own boxes, by its place in the list (`prices.1.floor`).
    product, bag, kilo = _pumba(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "68000", "65000", "63000"), _new(kilo, "1450", floor="1500")], manager)
    assert _fields(refused) == {"prices.1.floor": ["price.floor_above_retail"]}
    assert _price_count(shop_a) == 2


def test_each_kipimos_mistakes_are_said_together(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Both vipimo wrong at once: both said, each under its own place, so the person mends them in one go.
    product, bag, kilo = _pumba(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "68000.50"), _new(kilo, "1450", floor="1500")], manager)
    assert _fields(refused) == {
        "prices.0.retail": ["price.retail_invalid"],
        "prices.1.floor": ["price.floor_above_retail"],
    }


def test_the_day_and_the_note_are_the_sheets_and_said_once(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # The Sheet has one Kuanzia lini and one Sababu: a day gone by is said once, beside it, never once per kipimo.
    product, bag, kilo = _pumba(shop_a, side_a)
    yesterday = shop_today(shop_a) - dt.timedelta(days=1)
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "68000"), _new(kilo, "1450")], manager, day=yesterday)
    assert _fields(refused) == {"effective_from": ["price.date_past"]}

    # And on the demo, the seed's product from today with a note: the day and the note, each once (step 1's rule).
    settings.DEMO_SEED = True
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "68000"), _new(kilo, "1450")], manager, day=shop_today(shop_a), note="Bei mpya")
    assert _fields(refused) == {"effective_from": ["demo.prices_from_tomorrow"], "note": ["demo.no_note"]}
    assert _price_count(shop_a) == 2


def test_the_day_is_said_even_when_no_kipimo_gets_that_far(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # CAT-5's review: the day was said by set_price, so a send whose every kipimo was refused before it (one not this
    # product's) never said its day gone by, and a second Hifadhi met it. Now the day is said with the rest at once.
    product, _, _ = _pumba(shop_a, side_a)
    _, lick_bag, _ = _pumba(shop_a, side_a, name=LICK)
    yesterday = shop_today(shop_a) - dt.timedelta(days=1)
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(lick_bag, "9000")], manager, day=yesterday)
    assert _fields(refused) == {"effective_from": ["price.date_past"], "prices.0.unit": ["price.unit_unknown"]}


def test_a_stopped_kipimo_takes_no_price(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The Sheet never offers a stopped kipimo; one sent anyway is refused as a whole, under its place.
    product, bag, kilo = _pumba(shop_a, side_a)
    with shop_context(shop_a):
        make_default_unit(kilo, version=kilo.version, by=None)
        fresh = SellingUnit.objects.get(pk=bag.pk)
        change_selling_unit(
            fresh,
            version=fresh.version,
            name=fresh.name,
            word_one=fresh.word_one,
            word_many=fresh.word_many,
            is_weighed=fresh.is_weighed,
            barcode=fresh.barcode,
            status=SellingUnitStatus.ARCHIVED,
            by=None,
        )
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(kilo, "1450"), _new(bag, "68000")], manager)
    assert _fields(refused) == {"prices.1": ["selling_unit.archived"]}


def test_a_kipimo_of_another_product_or_twice_is_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Only a bug in the calling code sends either: the Sheet lists this product's vipimo, each once. A kipimo twice
    # would write two rows for one day, and which counts would hang on which was written last.
    product, bag, _ = _pumba(shop_a, side_a)
    _, lick_bag, _ = _pumba(shop_a, side_a, name=LICK)
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "68000"), _new(lick_bag, "9000"), _new(bag, "68500")], manager)
    assert _fields(refused) == {
        "prices.1.unit": ["price.unit_unknown"],
        "prices.2.unit": ["price.unit_twice"],
    }
    assert _price_count(shop_a) == 4


def test_no_price_at_all_is_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The Sheet sends nothing when nothing changed; an empty list reaching here is a bug, refused beside the list.
    product, _, _ = _pumba(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _change(product, [], manager)
    assert _fields(refused) == {"prices": ["price.none_sent"]}


def test_an_id_taken_is_said_beside_its_kipimo(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # A price id another row holds: said as the id taken, beside the kipimo's own price_id, never a server error.
    # A whole send that came twice is the route's to answer (CAT-5's Watch out); here, one id clashes.
    product, bag, kilo = _pumba(shop_a, side_a)
    [first] = _change(product, [_new(bag, "68000")], manager)
    again = NewPrice(unit_id=kilo.pk, price_id=first.pk, retail=Decimal("1450"))
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "69000"), again], manager)
    assert _fields(refused) == {"prices.1.price_id": ["id.taken"]}


def test_order_writer_on_foods_changes_only_a_foods_products_prices(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember
) -> None:
    # price.change on every side the product is sold on (Jack, CAT-1: B): the writer prices Vyakula's pumba, and not
    # the lick Dawa sells too. Refused before anything is read or saved.
    pumba, bag, _ = _pumba(shop_a, foods_a)
    lick, lick_bag, _ = _pumba(shop_a, side_a, foods_a, name=LICK)
    assert len(_change(pumba, [_new(bag, "68000")], writer)) == 1
    with pytest.raises(PermissionDenied):
        _change(lick, [_new(lick_bag, "9000")], writer)
    assert _price_count(shop_a) == 5


def test_the_key_asked_is_price_change(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    # Pinned: price.change and nothing else, so a new role's key reaches it exactly.
    product, bag, _ = _pumba(shop_a, side_a)
    with pytest.raises(PermissionDenied):
        _change(product, [_new(bag, "68000")], staff_a)
    with shop_context(shop_a):
        grant_permission(staff_a, Permission.PRICE_CHANGE, side=side_a, by=None)
    assert len(_change(product, [_new(bag, "68000")], staff_a)) == 1


def test_a_stopped_product_takes_no_price(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # A stopped product is off every counter; its prices wait for Rudisha, refused as the whole request's.
    product, bag, _ = _pumba(shop_a, side_a)
    with shop_context(shop_a):
        fresh_product = Product.objects.get(pk=product.pk)
        archive_product(fresh_product, version=fresh_product.version, reason="Haiuzwi tena", by=None)
    with pytest.raises(ValidationError) as refused:
        _change(product, [_new(bag, "68000")], manager)
    assert refused.value.code == "product.archived"


def test_a_person_of_another_shop_is_a_bug(shop_a: Shop, side_a: Side, staff_b: StaffMember) -> None:
    # T1: the route finds people in the one shop open; another shop's is a server error, before anything is read.
    product, bag, _ = _pumba(shop_a, side_a)
    with pytest.raises(ShopMismatch):
        _change(product, [_new(bag, "68000")], staff_b)


def test_each_new_price_is_recorded_for_the_laptops(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Each row gets its line, so the laptops have Monday's prices early and switch on Monday, offline too (03 §5.8).
    product, bag, kilo = _pumba(shop_a, side_a)
    rows = _change(product, [_new(bag, "68000"), _new(kilo, "1450")], manager)
    with shop_context(shop_a):
        recorded = set(
            Change.objects.filter(record_id__in=[row.pk for row in rows]).values_list("record_id", flat=True)
        )
    assert recorded == {row.pk for row in rows}
