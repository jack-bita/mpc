"""apps/catalog/tests/test_product_search.py — the server's search over a shop's products (03 §5.14, CAT-3).

What a typed text finds, in a shop of five made-up products:

    typed      finds                                  how
    pumba      Pumba ya mahindi                       its name holds it
    bran       Pumba ya mahindi                       an other name holds it
    kupe       Amitraz, Ivermectin                    the tag Kupe, switched on for both
    tick       Amitraz, Ivermectin                    a synonym of Kupe
    AMÍTRAZ    Amitraz                                case and accents don't count
    pmba       Pumba ya mahindi, as close             nothing holds it; "pumba" looks alike
    kupe       never Layers mash ("kuku")             something holds it, so no close pass runs
    tik        Amitraz, Ivermectin, as close          Kupe's synonym "tick" looks alike

Two passes (CAT-3's card): what holds the typed text first; only when nothing does, what comes close. "pmba" and
"pumba" look as alike to pg_trgm as "kupe" and "kuku" (0.4 both), so one pass with a bar low enough for the first would
bring the chicken feed for "kupe". The shop: shop A with Dawa (side_a) and Vyakula (foods_a), every product added by the
system. Fake data only: the repo is public.
"""

import uuid
from collections.abc import Iterable

import pytest
from django.db import connection
from django.db.models import QuerySet

from apps.catalog.models import Product, Tag, TagGroup
from apps.catalog.selectors import Found, products_found, tags_of
from apps.catalog.services import StartingSide, add_product, add_tag, change_product
from apps.core.tenancy import shop_context, system_context
from apps.shops.models import Shop, Side
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

AMITRAZ = "Amitraz 12.5% 100 ml"
IVERMECTIN = "Ivermectin 1% 50 ml"
PUMBA = "Pumba ya mahindi"
LAYERS = "Layers mash"
LICK = "Chumvi ya madini"


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


def _tag(shop: Shop, name: str, *synonyms: str, group: str = TagGroup.USE) -> Tag:
    with shop_context(shop):
        return add_tag(shop, tag_id=uuid.uuid7(), group=group, name=name, synonyms=synonyms, by=None)


def _add(shop: Shop, name: str, side: Side, *other_names: str, tags: Iterable[Tag] = ()) -> Product:
    with shop_context(shop):
        return add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side)],
            other_names=other_names,
            tags=list(tags),
            by=None,
        )


@pytest.fixture
def kupe(shop_a: Shop) -> Tag:
    return _tag(shop_a, "Kupe", "dawa ya kupe", "tick")


@pytest.fixture
def shop(shop_a: Shop, side_a: Side, foods_a: Side, kupe: Tag) -> Shop:
    minyoo = _tag(shop_a, "Minyoo", "worms")
    _add(shop_a, AMITRAZ, side_a, "dawa ya kuogesha", tags=[kupe])
    _add(shop_a, IVERMECTIN, side_a, "sindano ya minyoo", tags=[kupe, minyoo])
    _add(shop_a, PUMBA, foods_a, "bran")
    _add(shop_a, LAYERS, foods_a, "chakula cha kuku wa mayai")
    _add(shop_a, LICK, side_a, "mineral lick")
    return shop_a


def _search(shop: Shop, typed: str) -> tuple[set[str], bool]:
    # The names found, and whether they came only close.
    with shop_context(shop):
        found = products_found(Product.objects.all(), typed)
        return {product.name for product in found.products}, found.close


def test_search_finds_a_product_by_its_name(shop: Shop) -> None:
    assert _search(shop, "pumba") == ({PUMBA}, False)
    # Anywhere in the name, not only at its start.
    assert _search(shop, "mahindi") == ({PUMBA}, False)


def test_search_finds_a_product_by_its_other_names(shop: Shop) -> None:
    # "bran", the word an English-speaking customer says, is an other name of Pumba (CAT-1).
    assert _search(shop, "bran") == ({PUMBA}, False)


def test_search_finds_a_product_by_its_tag(shop: Shop) -> None:
    # Neither name says "kupe": the tag Kupe, switched on for both, does.
    assert _search(shop, "kupe") == ({AMITRAZ, IVERMECTIN}, False)


def test_search_finds_a_product_by_its_tags_synonym(shop: Shop) -> None:
    assert _search(shop, "tick") == ({AMITRAZ, IVERMECTIN}, False)
    assert _search(shop, "dawa ya kupe") == ({AMITRAZ, IVERMECTIN}, False)


def test_a_tag_switched_off_finds_nothing(shop: Shop, kupe: Tag) -> None:
    # Kupe taken off Ivermectin: its link stays, switched off (rule 7), and finds it no more.
    with shop_context(shop):
        product = Product.objects.get(name=IVERMECTIN)
        change_product(
            product,
            version=product.version,
            name=product.name,
            other_names=product.other_names,
            base_unit=product.base_unit_id,
            barcodes=product.barcodes,
            tracks_batches=product.tracks_batches,
            prescription_only=product.prescription_only,
            tags=[tag for tag in tags_of(product) if tag.pk != kupe.pk],
            by=None,
        )
    assert _search(shop, "kupe") == ({AMITRAZ}, False)


@pytest.mark.parametrize("typed", ["AMITRAZ", "Amítraz", "  amitraz  "])
def test_search_ignores_case_and_accents(shop: Shop, typed: str) -> None:
    # The spaces around what was typed don't count either.
    assert _search(shop, typed) == ({AMITRAZ}, False)


def test_a_products_own_accents_never_hide_it(shop: Shop, side_a: Side) -> None:
    # The accents typed into the product itself, not only into the search: folded the same way, both sides meet.
    _add(shop, "Asali ya Ñyuki", side_a, "miél")
    assert _search(shop, "nyuki") == ({"Asali ya Ñyuki"}, False)
    assert _search(shop, "miel") == ({"Asali ya Ñyuki"}, False)
    assert _search(shop, "ÑYUKI") == ({"Asali ya Ñyuki"}, False)


def test_search_tolerates_a_small_typo(shop: Shop) -> None:
    # A letter missing: nothing holds "pmba", so the close pass runs, and says it did.
    assert _search(shop, "pmba") == ({PUMBA}, True)


def test_a_close_match_reaches_through_tags(shop: Shop) -> None:
    # "tik" holds no word, but comes close to Kupe's synonym "tick".
    assert _search(shop, "tik") == ({AMITRAZ, IVERMECTIN}, True)


def test_close_matches_only_when_nothing_matches(shop: Shop) -> None:
    # "kupe" and "kuku" look as alike as "pmba" and "pumba": a close pass would bring the chicken feed. Something holds
    # "kupe", so none runs.
    names, close = _search(shop, "kupe")
    assert LAYERS not in names
    assert close is False


def test_percent_and_underscore_are_letters(shop: Shop) -> None:
    # In SQL's LIKE, % means "any letters" and _ "any one letter". Typed, they are letters: "1%" is Ivermectin's 1%,
    # never any word with a 1 in it (Amitraz's 12.5%).
    assert _search(shop, "1%") == ({IVERMECTIN}, False)
    # "pumba_ya" would hold "pumba ya" if _ meant any letter; as a letter, no word holds it: only the close pass finds.
    assert _search(shop, "pumba_ya")[1] is True


@pytest.mark.parametrize("typed", ["", "   "])
def test_blank_search_lists_everything(shop: Shop, typed: str) -> None:
    assert _search(shop, typed) == ({AMITRAZ, IVERMECTIN, PUMBA, LAYERS, LICK}, False)


def test_search_narrows_only_the_rows_it_is_given(shop: Shop, foods_a: Side) -> None:
    # The caller decides which products may be found (the person's sides, the active ones, CAT-3's route): the search
    # never adds one back. "tick" finds the two tick medicines in the shop; among Vyakula's products alone, nothing
    # holds it and nothing comes close.
    with shop_context(shop):
        rows: QuerySet[Product] = Product.objects.filter(name__in=[PUMBA, LAYERS])
        found: Found = products_found(rows, "tick")
        assert (list(found.products), found.close) == ([], True)


def test_a_close_pass_among_few_rows_says_what_it_found(shop: Shop) -> None:
    # The cost of a close pass, shown: among Vyakula's products, "kupe" holds nothing, so the close pass runs, and
    # "chakula cha kuku" comes as close as "pumba" does to "pmba". The page says these only come close (CAT-3).
    with shop_context(shop):
        found = products_found(Product.objects.filter(name__in=[PUMBA, LAYERS]), "kupe")
        assert ([product.name for product in found.products], found.close) == ([LAYERS], True)


def test_search_can_use_the_trigram_indexes(shop: Shop) -> None:
    # The two indexes hold the folded words of each product and each tag (catalog's 0007), and help only a query that
    # names the very same expression, casts and all: this test fails if the search and the index ever drift apart.
    # PostgreSQL picks a plan by its cost, and on five rows anything is cheap: it would read the table straight through,
    # or by the shop's own index. So it is told not to read straight through (enable_seqscan off, for this test's
    # transaction alone), and every shop is opened, as a system job does, so the shop's index has nothing to narrow:
    # the only index left that can find "kupe" is the search's, if it matches. In a shop of thousands, the search's
    # index wins by its cost alone. EXPLAIN prints the plan without running the query.
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL enable_seqscan = off")
    with system_context():
        plan = products_found(Product.objects.all(), "kupe").products.explain()
    assert "Bitmap Index Scan on catalog_product_search" in plan
    assert "Bitmap Index Scan on catalog_tag_search" in plan
