"""apps/catalog/tests/test_selling_units.py — the rules a selling unit keeps in its table itself (02 §6, P1, CAT-2).

A selling unit is a way of selling a product, its size counted in the product's base unit (E1):

    product              base unit   selling units (name · words for one and many · factor)
    Pumba ya mahindi     kg          Mfuko 50 kg · mfuko / mifuko · 50 (the default)    Kilo · kilo / kilo · 1
    Dawa ya minyoo       L           Chupa 100 ml · chupa / chupa · 0.1

These tests write rows directly, to prove the database's own rules (03 §5.6): the last guard, behind the services
(apps/catalog/services.py), which check the same first and answer with a code (test_selling_unit_services.py). Each test
works inside `shop_context(shop)`, as a visit does (CORE-2).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import Product, SellingUnit, SellingUnitStatus
from apps.catalog.tests.sql_by_hand import insert_copy
from apps.core.tenancy import shop_context
from apps.shops.models import Shop

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products, as a shop would type them.
PUMBA = "Pumba ya mahindi"
BAG = "Mfuko 50 kg"


@pytest.fixture
def product_of(shop_a: Shop) -> Callable[..., Product]:
    # A product row of shop A, written straight to the table, as the rules here are the table's own.
    def make(name: str = PUMBA) -> Product:
        with shop_context(shop_a):
            return Product.objects.create(shop=shop_a, name=name, base_unit_id="kg")

    return make


def bag(product: Product, **fields: object) -> SellingUnit:
    # A 50 kg bag of `product`, as an unsaved row; any field may be given another value.
    values: dict[str, object] = {
        "shop_id": product.shop_id,
        "product": product,
        "name": BAG,
        "word_one": "mfuko",
        "word_many": "mifuko",
        "factor": Decimal("50"),
        **fields,
    }
    return SellingUnit(**values)


def _codes(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a full_clean refusal holds, whichever field it is filed under.
    return {error.code for errors in refused.value.error_dict.values() for error in errors if error.code}


def test_factor_above_zero(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # P1: a bag of 0 kg would sell nothing out of the stock, and one below 0 would put kilos back with every sale.
    # A bottle of 100 ml in litres is 0.1: above 0, so kept. Refused beside the size's own box, for CAT-4's form.
    pumba = product_of()
    with shop_context(shop_a):
        bag(pumba, name="Chupa 100 ml", factor=Decimal("0.1")).full_clean()
        for factor in (Decimal("0"), Decimal("-50")):
            with pytest.raises(ValidationError) as refused:
                bag(pumba, factor=factor).full_clean()
            assert refused.value.message_dict.keys() == {"factor"}
            assert _codes(refused) == {"selling_unit.factor_invalid"}
            with pytest.raises(IntegrityError, match="catalog_sellingunit_factor_above_zero"), transaction.atomic():
                bag(pumba, factor=factor).save()
        # NaN, "not a number", which PostgreSQL counts above every number: Django refuses it before any save, but SQL
        # typed by hand doesn't, and the table refuses it all the same.
        litre = bag(pumba, name="Chupa 1 L", factor=Decimal("1"))
        litre.save()
        with pytest.raises(IntegrityError, match="catalog_sellingunit_factor_above_zero"), transaction.atomic():
            insert_copy(litre, id=uuid.uuid7(), name="Chupa NaN", factor=Decimal("NaN"))


def test_p1_factor_fixed_once_saved(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # P1: "Mfuko 50 kg" read later as 25 kg would take the wrong kilos out of stock, and leave the bag's prices wrong. A
    # new size is a new unit. The rest of the row changes freely: its name, its words, whether it is the default.
    pumba = product_of()
    with shop_context(shop_a):
        unit = bag(pumba)
        unit.save()
        rows = SellingUnit.objects.filter(pk=unit.pk)
        rows.update(name="Mfuko wa kilo 50", is_default=True)
        with pytest.raises(IntegrityError, match="factor is kept as it was first written"), transaction.atomic():
            rows.update(factor=Decimal("25"))
    unit.refresh_from_db()
    assert (unit.name, unit.factor) == ("Mfuko wa kilo 50", Decimal("50.000"))


def test_unit_stays_on_its_product(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # A unit moved to another product would carry its prices with it: the bag of pumba priced as a bag of salt.
    pumba = product_of()
    salt = product_of("Chumvi ya ng'ombe")
    with shop_context(shop_a):
        unit = bag(pumba)
        unit.save()
        with pytest.raises(IntegrityError, match="product_id is kept as it was first written"), transaction.atomic():
            SellingUnit.objects.filter(pk=unit.pk).update(product=salt)
    unit.refresh_from_db()
    assert unit.product_id == pumba.pk


def test_unit_name_unique_on_its_product_whatever_the_case(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # Two units called "Mfuko 50 kg" and "MFUKO 50 KG" on one product would be one choice to a seller, with two prices.
    # Another product has a "Mfuko 50 kg" of its own.
    pumba = product_of()
    salt = product_of("Chumvi ya ng'ombe")
    with shop_context(shop_a):
        bag(pumba).save()
        bag(salt).save()
        with pytest.raises(ValidationError) as refused:
            bag(pumba, name="MFUKO 50 KG").full_clean()
        assert _codes(refused) == {"selling_unit.name_taken"}
        with pytest.raises(IntegrityError, match="catalog_sellingunit_name_unique"), transaction.atomic():
            bag(pumba, name="MFUKO 50 KG").save()


def test_archived_unit_frees_its_name(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # A bag of 50 kg typed as 5 is archived, and added again, right, under the same name (P1: a new size is a new unit).
    pumba = product_of()
    with shop_context(shop_a):
        bag(pumba, factor=Decimal("5"), status=SellingUnitStatus.ARCHIVED).save()
        bag(pumba).full_clean()
        bag(pumba).save()


def test_unit_words_trimmed_and_never_blank(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # The counter shows the name, and the stock is written with the two words ("mifuko 26 + kilo 35.5"): spaces around
    # one would show in every line, and a blank one would leave a count with no word. Spaces don't count against the
    # length: a word of the longest length, typed with a space before and after, is kept, trimmed.
    pumba = product_of()
    name, word = "M" * 40, "m" * 20
    with shop_context(shop_a):
        unit = bag(pumba, name=f" {name} ", word_one=" mfuko ", word_many=f" {word} ", barcode=" 6001234 ")
        unit.full_clean()
        assert (unit.name, unit.word_one, unit.word_many, unit.barcode) == (name, "mfuko", word, "6001234")

        with pytest.raises(ValidationError) as refused:
            bag(pumba, name="  ", word_one="", word_many="   ").full_clean()
        assert refused.value.message_dict.keys() == {"name", "word_one", "word_many"}
        assert _codes(refused) == {"selling_unit.name_blank", "selling_unit.word_blank"}
        for blank in ({"name": ""}, {"word_one": ""}, {"word_many": ""}):
            with pytest.raises(IntegrityError, match="not_blank"), transaction.atomic():
                bag(pumba, **blank).save()


def test_one_default_unit_per_product(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # The default is the counter's first pick: two would leave the counter guessing. Another product has its own.
    pumba = product_of()
    salt = product_of("Chumvi ya ng'ombe")
    with shop_context(shop_a):
        bag(pumba, is_default=True).save()
        bag(salt, is_default=True).save()
        bag(pumba, name="Kilo", word_one="kilo", word_many="kilo", factor=Decimal("1")).save()
        with pytest.raises(IntegrityError, match="catalog_sellingunit_one_default"), transaction.atomic():
            bag(pumba, name="Mfuko 25 kg", factor=Decimal("25"), is_default=True).save()


def test_default_unit_is_active(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # An archived unit is off the counter, so it can't be its first pick.
    pumba = product_of()
    with shop_context(shop_a):
        with pytest.raises(ValidationError) as refused:
            bag(pumba, is_default=True, status=SellingUnitStatus.ARCHIVED).full_clean()
        assert _codes(refused) == {"selling_unit.default_archived"}
        with pytest.raises(IntegrityError, match="catalog_sellingunit_default_active"), transaction.atomic():
            bag(pumba, is_default=True, status=SellingUnitStatus.ARCHIVED).save()


def test_selling_unit_status_known(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # Only active or archived: a third word would reach the laptops as a status no screen understands.
    pumba = product_of()
    with shop_context(shop_a), pytest.raises(IntegrityError, match="catalog_sellingunit_status_known"):
        bag(pumba, status="sold_out").save()


def test_selling_units_never_deleted(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # Rule 7: a unit is archived, never deleted: its prices name it, and a sale's line or a delivery will one day too.
    pumba = product_of()
    with shop_context(shop_a):
        unit = bag(pumba)
        unit.save()
        with pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
            SellingUnit.objects.filter(pk=unit.pk).delete()
    unit.refresh_from_db()
