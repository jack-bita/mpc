"""apps/catalog/tests/test_products.py — the rules a product and its sides keep in the tables themselves (02 §6, CAT-1).

A product is one thing the shop sells, shared by its sides: one name and one price (spec §6). A ProductSide is the
product on one side, with that side's own shelf label and reorder level:

    product                       base unit   ProductSide rows
    Chumvi ya ng'ombe             kg          Dawa (shelf "Rafu 2")   Vyakula (reorder at 50 kg)
    Dawa ya minyoo                L           Dawa
    Pumba                         kg          Vyakula

These tests write rows directly, to prove the database's own rules (03 §5.6): the last guard, behind the services
(apps/catalog/services.py), which check the same first and answer with a code (test_product_services.py). Each test
works inside `shop_context(shop)`, as a visit does (CORE-2).
"""

from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.catalog.models import Product, ProductSide, ProductStatus, Unit
from apps.core.tenancy import shop_context
from apps.shops.models import Shop, Side
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products, as a shop would type them.
LICK = "Chumvi ya ng'ombe"


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    # Shop A's second side, beside side_a (Dawa), made the way the app makes one (SHOP-2).
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def product_of(shop_a: Shop) -> Callable[..., Product]:
    # A product row of shop A, written straight to the table, as the rules here are the table's own.
    def make(name: str = LICK, **fields: object) -> Product:
        with shop_context(shop_a):
            return Product.objects.create(shop=shop_a, name=name, base_unit_id="kg", **fields)

    return make


def _codes(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a full_clean refusal holds, whichever field it is filed under.
    return {error.code for errors in refused.value.error_dict.values() for error in errors if error.code}


def test_active_name_unique_whatever_the_case(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # Two active products called "Pumba" and "PUMBA" would be one product to a seller searching, with two stocks and
    # two prices.
    product_of("Pumba")

    with shop_context(shop_a):
        with pytest.raises(ValidationError) as refused:
            Product(shop=shop_a, name="PUMBA", base_unit_id="kg").full_clean()
        assert _codes(refused) == {"product.name_taken"}
        with pytest.raises(IntegrityError, match="catalog_product_name_unique"):
            Product.objects.create(shop=shop_a, name="PUMBA", base_unit_id="kg")


def test_a_taken_name_is_said_beside_the_name(shop_a: Shop, product_of: Callable[..., Product]) -> None:
    # The rule reads the name in small letters, an expression, which Django would say for the whole row; the form shows
    # it beside the name's box instead, as add_product says it when two adds race past the check (CAT-4).
    product_of("Pumba")

    with shop_context(shop_a), pytest.raises(ValidationError) as refused:
        Product(shop=shop_a, name="PUMBA", base_unit_id="kg").full_clean()
    assert {field: [error.code for error in errors] for field, errors in refused.value.error_dict.items()} == {
        "name": ["product.name_taken"]
    }


def test_archived_product_frees_its_name(shop_a: Shop, shop_b: Shop, product_of: Callable[..., Product]) -> None:
    # An archived product frees its name, as a shop may stop one brand and start another under the old name; another
    # shop has a "Pumba" of its own.
    product_of("Pumba", status=ProductStatus.ARCHIVED)
    product_of("Pumba")

    with shop_context(shop_b):
        Product.objects.create(shop=shop_b, name="Pumba", base_unit_id="kg")


def test_product_name_trimmed_and_never_blank(shop_a: Shop) -> None:
    # A name of spaces alone would show as an empty line on every list; spaces around a name would let "Pumba " sit
    # beside "Pumba" as two products.
    with shop_context(shop_a):
        product = Product(shop=shop_a, name="  Pumba ", base_unit_id="kg")
        product.full_clean()
        assert product.name == "Pumba"

        with pytest.raises(ValidationError) as refused:
            Product(shop=shop_a, name="   ", base_unit_id="kg").full_clean()
        assert _codes(refused) == {"product.name_blank"}
        with pytest.raises(IntegrityError, match="catalog_product_name_not_blank"):
            Product.objects.create(shop=shop_a, name="", base_unit_id="kg")


def test_full_length_words_with_spaces_around_are_kept(shop_a: Shop, side_a: Side) -> None:
    # Spaces a person typed around a word don't count against its length: they are trimmed before the length is checked,
    # so a name of the longest length, typed with a space before and after, is kept, trimmed. The same for a word of the
    # other names, and a shelf label.
    name, word, label = "P" * 100, "b" * 100, "R" * 20
    with shop_context(shop_a):
        product = Product(shop=shop_a, name=f" {name} ", base_unit_id="kg", other_names=[f" {word} "])
        product.full_clean()
        product.save()
        row = ProductSide(shop=shop_a, product=product, side=side_a, shelf_label=f" {label} ")
        row.full_clean()

    assert (product.name, product.other_names, row.shelf_label) == (name, [word], label)


def test_other_names_trimmed_and_once(shop_a: Shop) -> None:
    # The words customers say, which the search reads (CAT-3, CAT-7): each trimmed, the empty ones dropped, and a word
    # kept once whatever its letter case, as the search ignores case anyway. The first spelling typed stays. The same
    # for the barcodes, which scanning will read (Later).
    with shop_context(shop_a):
        product = Product(
            shop=shop_a,
            name="Pumba",
            base_unit_id="kg",
            other_names=["  bran ", "", "Bran", "makapi", "   "],
            barcodes=[" 6001234 ", "6001234", ""],
        )
        product.full_clean()

    assert product.other_names == ["bran", "makapi"]
    assert product.barcodes == ["6001234"]


def test_product_status_known(shop_a: Shop) -> None:
    # Only active or archived: a third word would reach the laptops as a status no screen understands.
    with shop_context(shop_a), pytest.raises(IntegrityError, match="catalog_product_status_known"):
        Product.objects.create(shop=shop_a, name="Pumba", base_unit_id="kg", status="sold_out")


def test_base_unit_kept_while_a_product_counts_in_it(product_of: Callable[..., Product]) -> None:
    # PROTECT: a unit a product's stock is counted in can't vanish from under it (rule 7).
    product_of()

    with pytest.raises(ProtectedError):
        Unit.objects.get(code="kg").delete()


def test_product_on_a_side_once(shop_a: Shop, side_a: Side, foods_a: Side, product_of: Callable[..., Product]) -> None:
    # One row per product and side: two would give the side two shelf labels and two reorder levels for one product.
    # The same product on the other side is its second row, as the mineral lick sits on both.
    lick = product_of()
    with shop_context(shop_a):
        ProductSide.objects.create(shop=shop_a, product=lick, side=side_a)
        ProductSide.objects.create(shop=shop_a, product=lick, side=foods_a)

        with pytest.raises(ValidationError) as refused:
            ProductSide(shop=shop_a, product=lick, side=side_a).full_clean()
        assert _codes(refused) == {"product_side.taken"}
        with pytest.raises(IntegrityError, match="catalog_productside_once"):
            ProductSide.objects.create(shop=shop_a, product=lick, side=side_a)


def test_reorder_level_and_quantity_make_sense(shop_a: Shop, side_a: Side, product_of: Callable[..., Product]) -> None:
    # A reorder level is when to buy more: 0 means "when it runs out", below 0 never comes. The quantity is how much to
    # buy: none at all is no order. Both may be empty: no reminder for this product here.
    lick = product_of()
    with shop_context(shop_a):
        ProductSide(shop=shop_a, product=lick, side=side_a, reorder_level=Decimal("0")).full_clean()

        # atomic(): a refused statement spoils the transaction around it, so each refusal gets one of its own, and the
        # test goes on after it.
        with (
            pytest.raises(IntegrityError, match="catalog_productside_reorder_level_not_negative"),
            transaction.atomic(),
        ):
            ProductSide.objects.create(shop=shop_a, product=lick, side=side_a, reorder_level=Decimal("-1"))
        with pytest.raises(IntegrityError, match="catalog_productside_reorder_qty_above_zero"), transaction.atomic():
            ProductSide.objects.create(shop=shop_a, product=lick, side=side_a, reorder_qty=Decimal("0"))


def test_shelf_label_trimmed(shop_a: Shop, side_a: Side, product_of: Callable[..., Product]) -> None:
    # The search reads the shelf label too (CAT-7): " Rafu 2 " finds nothing a seller types.
    lick = product_of()
    with shop_context(shop_a):
        row = ProductSide(shop=shop_a, product=lick, side=side_a, shelf_label="  Rafu 2 ")
        row.full_clean()

    assert row.shelf_label == "Rafu 2"


def test_catalog_rows_are_never_deleted(shop_a: Shop, side_a: Side, product_of: Callable[..., Product]) -> None:
    # Rule 7: a product is archived, and taken off a side by `sold_here`, never deleted. PROTECT keeps a row something
    # links to; the trigger in the migration refuses a DELETE of every row, whatever links to it, as a sale's line, a
    # count or a delivery will one day name each of them.
    lick = product_of()
    pumba = product_of("Pumba")
    with shop_context(shop_a):
        row = ProductSide.objects.create(shop=shop_a, product=lick, side=side_a)
        with pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
            ProductSide.objects.filter(pk=row.pk).delete()
        with pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
            Product.objects.filter(pk=pumba.pk).delete()
