"""apps/sync/tests/test_catalog_rows.py — which of a shop's catalog rows its laptops hold, and which fields (CAT-6; 03
§6.1, §6.4).

The counter sells offline from the laptop's own copy of the product list. Six lists make it, each with the rows a laptop
gets and the fields it may see (apps/sync/selectors.py, apps/sync/api/serializers.py):

    list           a laptop gets                                         not sent
    tag            every tag of the shop, with its synonyms              —
    product        the products on sale, with their photo's id           an archived product
    product_side   where each product is sold, with its shelf label      a side switched off (sold_here)
    product_tag    the tags on each product                              a tag taken off (is_on)
    selling_unit   each kipimo in use                                    a stopped kipimo
    price          each kipimo's price of today, and every one to come   a price over, and a same-day row fixed since

Each list keeps its rows by their own state, never their parent's: archiving Pumba writes a line for Pumba alone, so
its sides, tags, vipimo and prices stay listed, and a laptop filled while it was archived still has them when it comes
back. The laptop leaves them out by their product (CAT-1's note). No list holds a buying price (test_bootstrap_secrets).

Pumba ya mahindi is sold on Dawa and Vyakula: a bag at 65,000 (jumla 62,000, floor 60,000) and a kilo at 1,400. Fake
data only: the repo is public (03 §10).
"""

import json
import uuid
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest
from django.db.models import Model, QuerySet
from rest_framework import serializers
from rest_framework.renderers import JSONRenderer

from apps.catalog.models import Price, Product, ProductSide, ProductTag, SellingUnit, SellingUnitStatus, Tag, TagGroup
from apps.catalog.services import (
    NewUnit,
    StartingSide,
    add_product_with_units,
    add_selling_unit,
    add_tag,
    archive_product,
    change_product,
    change_product_side,
    change_selling_unit,
    set_price,
    set_product_photo,
)
from apps.core.tenancy import ShopMismatch, shop_context
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side
from apps.sync.api.serializers import (
    PriceRecord,
    ProductRecord,
    ProductSideRecord,
    ProductTagRecord,
    SellingUnitRecord,
    TagRecord,
)
from apps.sync.selectors import (
    price_rows,
    product_rows,
    product_side_rows,
    product_tag_rows,
    selling_unit_rows,
    tag_rows,
)

pytestmark = pytest.mark.django_db

# The first bytes every JPEG starts with, and some of our own: the server knows a photo by its first bytes (CTRL-3).
BAG_PHOTO = b"\xff\xd8\xff\xe0" + b"a bag of bran, made up " * 40

# Each list, as the registry will name it: its rows and its fields.
LISTS: dict[str, tuple[Callable[[Shop], QuerySet[Any]], type[serializers.ModelSerializer[Any]]]] = {
    "tag": (tag_rows, TagRecord),
    "product": (product_rows, ProductRecord),
    "product_side": (product_side_rows, ProductSideRecord),
    "product_tag": (product_tag_rows, ProductTagRecord),
    "selling_unit": (selling_unit_rows, SellingUnitRecord),
    "price": (price_rows, PriceRecord),
}


def sent(code: str, shop: Shop) -> list[dict[str, Any]]:
    # What a laptop of `shop` gets of one list, as JSON, which is all a laptop ever sees. Read inside the shop, as the
    # device's visit opens it (DeviceView).
    rows, record = LISTS[code]
    with shop_context(shop):
        data = record(rows(shop), many=True).data
    answer: list[dict[str, Any]] = json.loads(JSONRenderer().render(data))
    return answer


def ids(code: str, shop: Shop) -> set[str]:
    return {row["id"] for row in sent(code, shop)}


def fresh[M: Model](row: M) -> M:
    # The row as it is now, with its version, for a service that changes it.
    return type(row).objects.get(pk=row.pk)  # type: ignore[attr-defined, no-any-return]


@pytest.fixture
def dawa(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="D", name="Dawa", by=None)


@pytest.fixture
def vyakula(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def chakula(shop_a: Shop) -> Tag:
    # A tag Pumba carries, with a synonym the counter's search reads (CAT-7).
    with shop_context(shop_a):
        return add_tag(
            shop_a, tag_id=uuid.uuid7(), group=TagGroup.USE, name="Chakula cha ng'ombe", synonyms=["lishe"], by=None
        )


@pytest.fixture
def pumba(shop_a: Shop, dawa: Side, vyakula: Side, chakula: Tag) -> Product:
    # Pumba on both sides, its shelf label on Dawa, a bag and a kilo from today, added by the system.
    with shop_context(shop_a):
        return add_product_with_units(
            shop_a,
            product_id=uuid.uuid7(),
            name="Pumba ya mahindi",
            base_unit="kg",
            sides=[StartingSide(dawa, shelf_label="A3", reorder_level=Decimal(100)), StartingSide(vyakula)],
            units=[
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Mfuko 50 kg",
                    word_one="mfuko",
                    word_many="mifuko",
                    factor=Decimal(50),
                    retail=Decimal(65000),
                    jumla=Decimal(62000),
                    floor=Decimal(60000),
                ),
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Kilo",
                    word_one="kilo",
                    word_many="kilo",
                    factor=Decimal(1),
                    retail=Decimal(1400),
                    is_weighed=True,
                ),
            ],
            tags=[chakula],
            other_names=["pumba"],
            by=None,
        )


def units_of(product: Product) -> tuple[SellingUnit, SellingUnit]:
    # The bag and the kilo, by their factor.
    with shop_context(product.shop_id):
        bag = SellingUnit.objects.get(product=product, factor=50)
        kilo = SellingUnit.objects.get(product=product, factor=1)
    return bag, kilo


def test_every_tag_is_sent_with_its_synonyms(shop_a: Shop, chakula: Tag) -> None:
    assert sent("tag", shop_a) == [
        {"id": str(chakula.pk), "group": "use", "name": "Chakula cha ng'ombe", "synonyms": ["lishe"]}
    ]


def test_a_product_on_sale_is_sent_with_what_the_counter_needs(shop_a: Shop, pumba: Product) -> None:
    # No status (only those on sale are sent), and no buying price, which isn't on the product's own row anyway.
    assert sent("product", shop_a) == [
        {
            "id": str(pumba.pk),
            "name": "Pumba ya mahindi",
            "other_names": ["pumba"],
            "base_unit": "kg",
            "barcodes": [],
            "tracks_batches": False,
            "prescription_only": False,
            "photo": None,
        }
    ]


def test_a_products_row_names_its_photo_and_nothing_more(shop_a: Shop, pumba: Product) -> None:
    # Jack, CAT-6: A. The laptop knows which photo, by its id, and downloads nothing yet: the card that first shows a
    # photo at the counter asks for it then, as the workers' faces are asked for (PPL-14).
    photo_id = uuid.uuid7()
    with shop_context(shop_a):
        set_product_photo(fresh(pumba), photo_id=photo_id, instead_of=None, content=BAG_PHOTO, by=None)

    [row] = sent("product", shop_a)
    assert row["photo"] == str(photo_id)


def test_where_a_product_is_sold_is_sent_with_its_shelf_label(
    shop_a: Shop, pumba: Product, dawa: Side, vyakula: Side
) -> None:
    # Not the reorder amounts: stock's, for the office (STK).
    rows = sorted(sent("product_side", shop_a), key=lambda row: row["side"] != str(dawa.pk))
    assert [{key: value for key, value in row.items() if key != "id"} for row in rows] == [
        {"product": str(pumba.pk), "side": str(dawa.pk), "shelf_label": "A3"},
        {"product": str(pumba.pk), "side": str(vyakula.pk), "shelf_label": ""},
    ]


def test_the_tags_on_a_product_are_sent(shop_a: Shop, pumba: Product, chakula: Tag) -> None:
    [row] = sent("product_tag", shop_a)
    assert {key: value for key, value in row.items() if key != "id"} == {
        "product": str(pumba.pk),
        "tag": str(chakula.pk),
    }


def test_each_kipimo_is_sent_with_how_it_is_counted(shop_a: Shop, pumba: Product) -> None:
    bag, kilo = units_of(pumba)
    assert sorted(sent("selling_unit", shop_a), key=lambda row: row["name"]) == [
        {
            "id": str(kilo.pk),
            "product": str(pumba.pk),
            "name": "Kilo",
            "word_one": "kilo",
            "word_many": "kilo",
            "factor": "1.000",
            "is_weighed": True,
            "barcode": "",
            "is_default": kilo.is_default,
        },
        {
            "id": str(bag.pk),
            "product": str(pumba.pk),
            "name": "Mfuko 50 kg",
            "word_one": "mfuko",
            "word_many": "mifuko",
            "factor": "50.000",
            "is_weighed": False,
            "barcode": "",
            "is_default": bag.is_default,
        },
    ]


def test_a_price_is_sent_as_the_counter_sells_at_it(shop_a: Shop, pumba: Product) -> None:
    # Money as strings (ADR-0024). The floor travels: a seller bargains down to it offline (SALE-5). Not the note, nor
    # who set it: the office's (Historia ya bei).
    bag, _kilo = units_of(pumba)
    [row] = [row for row in sent("price", shop_a) if row["selling_unit"] == str(bag.pk)]
    assert {key: value for key, value in row.items() if key != "id"} == {
        "selling_unit": str(bag.pk),
        "retail": "65000.00",
        "jumla": "62000.00",
        "floor": "60000.00",
        "effective_from": shop_today(shop_a).isoformat(),
    }


def test_an_archived_product_leaves_but_its_rows_stay(shop_a: Shop, pumba: Product) -> None:
    # Archiving writes a line for Pumba alone: its other rows stay listed, so a laptop filled meanwhile still holds them
    # when Pumba comes back. The laptop leaves them out by their product.
    with shop_context(shop_a):
        archive_product(fresh(pumba), version=fresh(pumba).version, reason="Haiuzwi tena", by=None)

    assert sent("product", shop_a) == []
    assert len(sent("product_side", shop_a)) == 2
    assert len(sent("product_tag", shop_a)) == 1
    assert len(sent("selling_unit", shop_a)) == 2
    assert len(sent("price", shop_a)) == 2


def test_a_side_switched_off_is_not_sent(shop_a: Shop, pumba: Product, dawa: Side, vyakula: Side) -> None:
    # Pumba no longer sold on Vyakula: the Vyakula counter must stop offering it (CAT-11's note).
    with shop_context(shop_a):
        row = ProductSide.objects.get(product=pumba, side=vyakula)
        change_product_side(
            row, version=row.version, sold_here=False, shelf_label="", reorder_level=None, reorder_qty=None, by=None
        )

    assert [row["side"] for row in sent("product_side", shop_a)] == [str(dawa.pk)]


def test_a_tag_taken_off_is_not_sent(shop_a: Shop, pumba: Product) -> None:
    with shop_context(shop_a):
        now = fresh(pumba)
        change_product(
            now,
            version=now.version,
            name=now.name,
            other_names=now.other_names,
            base_unit=now.base_unit_id,
            barcodes=now.barcodes,
            tracks_batches=now.tracks_batches,
            prescription_only=now.prescription_only,
            tags=[],
            by=None,
        )
        assert ProductTag.objects.filter(product=pumba, is_on=False).exists()

    assert sent("product_tag", shop_a) == []
    # The tag itself stays: it is the shop's, and another product may carry it.
    assert len(sent("tag", shop_a)) == 1


def test_a_stopped_kipimo_is_not_sent_but_its_prices_stay(shop_a: Shop, pumba: Product) -> None:
    # The kilo stopped writes a line for the kilo alone, as archiving does for a product.
    bag, kilo = units_of(pumba)
    with shop_context(shop_a):
        now = fresh(kilo)
        change_selling_unit(
            now,
            version=now.version,
            name=now.name,
            word_one=now.word_one,
            word_many=now.word_many,
            is_weighed=now.is_weighed,
            barcode=now.barcode,
            status=SellingUnitStatus.ARCHIVED,
            by=None,
        )

    assert ids("selling_unit", shop_a) == {str(bag.pk)}
    assert {row["selling_unit"] for row in sent("price", shop_a)} == {str(bag.pk), str(kilo.pk)}


def test_todays_price_and_every_one_to_come_are_sent_one_a_day(shop_a: Shop, pumba: Product) -> None:
    # The bag: 65,000 from today (the fixture's). Then 68,000 from tomorrow, fixed the same day to 67,000 (the row
    # written last counts, 02 §6), and 70,000 from next week. Today's 65,000 replaced the one before it, which would
    # be yesterday's row; no laptop needs a price that is over. The fix's id is made first, so it is the smaller, as
    # on a phone whose clock is behind: only the order the rows were written in picks the fix, never their ids.
    bag, _kilo = units_of(pumba)
    fix_id = uuid.uuid7()
    typo_id = uuid.uuid7()
    assert fix_id < typo_id
    with shop_context(shop_a):
        today = shop_today(shop_a)
        tomorrow, next_week = today + timedelta(days=1), today + timedelta(days=7)
        set_price(bag, price_id=typo_id, retail=Decimal(68000), effective_from=tomorrow, by=None)
        fixed = set_price(bag, price_id=fix_id, retail=Decimal(67000), effective_from=tomorrow, by=None)
        later = set_price(bag, price_id=uuid.uuid7(), retail=Decimal(70000), effective_from=next_week, by=None)
        todays = Price.objects.get(selling_unit=bag, effective_from=today)

    of_the_bag = [row for row in sent("price", shop_a) if row["selling_unit"] == str(bag.pk)]
    assert [(row["id"], row["retail"]) for row in of_the_bag] == [
        (str(todays.pk), "65000.00"),
        (str(fixed.pk), "67000.00"),
        (str(later.pk), "70000.00"),
    ]


def test_tomorrows_price_takes_todays_place_when_its_day_comes(shop_a: Shop, pumba: Product) -> None:
    # The bag is 65,000 today and 68,000 from tomorrow: today a laptop gets both, and switches by itself at midnight
    # (priceOn). Tomorrow, 65,000 is over, so a laptop filled then gets 68,000 alone. The shop's day is moved on by a
    # day, as the server reads it.
    bag, _kilo = units_of(pumba)
    with shop_context(shop_a):
        today = shop_today(shop_a)
        todays = Price.objects.get(selling_unit=bag, effective_from=today)
        coming = set_price(
            bag, price_id=uuid.uuid7(), retail=Decimal(68000), effective_from=today + timedelta(days=1), by=None
        )

    def of_the_bag() -> list[str]:
        return [row["id"] for row in sent("price", shop_a) if row["selling_unit"] == str(bag.pk)]

    assert of_the_bag() == [str(todays.pk), str(coming.pk)]
    with mock.patch("apps.sync.selectors.shop_today", return_value=today + timedelta(days=1)):
        assert of_the_bag() == [str(coming.pk)]


def old_price(unit: SellingUnit, retail: int, days_ago: int) -> Price:
    # A price from a day gone by. No service sets one (a price starts today at the earliest, CAT-5), so it is written
    # past the service, as a price set back then would have been saved.
    with shop_context(unit.shop_id):
        return Price.objects.create(
            shop_id=unit.shop_id,
            selling_unit=unit,
            retail=Decimal(retail),
            effective_from=shop_today(unit.shop) - timedelta(days=days_ago),
        )


def test_a_price_that_is_over_is_not_sent(shop_a: Shop, pumba: Product) -> None:
    # The bag was 63,000 a month ago; today's 65,000 replaced it, so no laptop needs it.
    bag, _kilo = units_of(pumba)
    over = old_price(bag, 63000, days_ago=30)

    assert str(over.pk) not in ids("price", shop_a)


def test_a_price_still_in_force_from_long_ago_is_sent(shop_a: Shop, pumba: Product) -> None:
    # A half bag whose price was set a month ago and never changed: it is today's price, and the laptop needs it.
    with shop_context(shop_a):
        half = add_selling_unit(
            fresh(pumba),
            unit_id=uuid.uuid7(),
            name="Nusu mfuko",
            word_one="nusu mfuko",
            word_many="nusu mifuko",
            factor=Decimal(25),
            by=None,
        )
    still = old_price(half, 33000, days_ago=30)

    assert str(still.pk) in ids("price", shop_a)


@pytest.mark.parametrize("code", list(LISTS))
def test_each_list_keeps_to_its_own_shop(code: str, shop_a: Shop, shop_b: Shop, pumba: Product) -> None:
    # Shop B has a product of its own; shop A's laptops never get it, nor B's laptops A's (T1).
    with shop_context(shop_b):
        side = add_side(shop=shop_b, code="P", name="Pembejeo", by=None)
        tag = add_tag(shop_b, tag_id=uuid.uuid7(), group=TagGroup.USE, name="Udongo", by=None)
        add_product_with_units(
            shop_b,
            product_id=uuid.uuid7(),
            name="Mbolea ya Jirani",
            base_unit="kg",
            sides=[StartingSide(side)],
            units=[
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Mfuko",
                    word_one="mfuko",
                    word_many="mifuko",
                    factor=Decimal(25),
                    retail=Decimal(54321),
                )
            ],
            tags=[tag],
            by=None,
        )

    a_rows, b_rows = ids(code, shop_a), ids(code, shop_b)
    assert a_rows and b_rows
    assert not a_rows & b_rows


@pytest.mark.parametrize("code", list(LISTS))
def test_each_list_is_read_only_inside_its_own_shop(code: str, shop_a: Shop, shop_b: Shop) -> None:
    # T1: with another shop open, the guard would hide shop A's rows and a laptop would get an empty list without a
    # word. Refused loudly instead, as the other lists are.
    rows, _record = LISTS[code]
    with shop_context(shop_b), pytest.raises(ShopMismatch):
        rows(shop_a)
