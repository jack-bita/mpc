"""apps/catalog/tests/test_tags.py — the rules a tag and a product's tags keep in the tables themselves (02 §6, CAT-1).

A tag is one of the shop's words, in one of four groups, with the other words people say for it. A seller who types
"dawa ya kupe" finds every tick medicine, as each carries the tag Kupe (CAT-3, CAT-7):

    group    tag        synonyms             products carrying it
    animal   Ng'ombe    cattle, ng'ombe      Chumvi ya ng'ombe, Dawa ya minyoo
    use      Kupe       ticks                Dawa ya kupe
    type     Madini     minerals             Chumvi ya ng'ombe

A product's tag is a ProductTag row. Taken off, the row stays, switched off (`is_on`), as a product taken off a side
keeps its row (rule 7). These tests write rows directly, to prove the database's own rules (03 §5.6); who may write
them is the services' (test_tag_services.py).
"""

import json
from collections.abc import Callable

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import Product, ProductTag, Tag, TagGroup
from apps.core.tenancy import shop_context
from apps.shops.models import Shop

pytestmark = pytest.mark.django_db


@pytest.fixture
def tag_of(shop_a: Shop) -> Callable[..., Tag]:
    # A tag row of shop A, written straight to the table, as the rules here are the table's own.
    def make(name: str = "Ng'ombe", group: str = TagGroup.ANIMAL, **fields: object) -> Tag:
        with shop_context(shop_a):
            return Tag.objects.create(shop=shop_a, group=group, name=name, **fields)

    return make


@pytest.fixture
def lick(shop_a: Shop) -> Product:
    with shop_context(shop_a):
        return Product.objects.create(shop=shop_a, name="Chumvi ya ng'ombe", base_unit_id="kg")


def _listed_with_sentences() -> set[str]:
    # The codes a screen may show, each with its two sentences (shared/error-codes.json, CORE-8).
    listed = json.loads((settings.BASE_DIR.parent / "shared" / "error-codes.json").read_text())
    return {code for group in listed["sentences"] for code in group["codes"]}


def _codes(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a full_clean refusal holds, whichever field it is filed under.
    return {error.code for errors in refused.value.error_dict.values() for error in errors if error.code}


def test_tag_name_unique_in_its_group(shop_a: Shop, shop_b: Shop, tag_of: Callable[..., Tag]) -> None:
    # Two animals called Ng'ombe and NG'OMBE would split one word's products in two. The same word may sit in another
    # group: Madini as a use (for growth) and as a type (a mineral lick). Another shop has its own Ng'ombe.
    tag_of("Ng'ombe")
    tag_of("Madini", TagGroup.USE)
    tag_of("Madini", TagGroup.TYPE)
    with shop_context(shop_b):
        Tag.objects.create(shop=shop_b, group=TagGroup.ANIMAL, name="Ng'ombe")

    with shop_context(shop_a):
        with pytest.raises(ValidationError) as refused:
            Tag(shop=shop_a, group=TagGroup.ANIMAL, name="NG'OMBE").full_clean()
        assert _codes(refused) == {"tag.name_taken"}
        with pytest.raises(IntegrityError, match="catalog_tag_name_unique"):
            Tag.objects.create(shop=shop_a, group=TagGroup.ANIMAL, name="NG'OMBE")


def test_tag_name_trimmed_and_never_blank(shop_a: Shop) -> None:
    with shop_context(shop_a):
        tag = Tag(shop=shop_a, group=TagGroup.USE, name=" Kupe  ")
        tag.full_clean()
        assert tag.name == "Kupe"

        with pytest.raises(ValidationError) as refused:
            Tag(shop=shop_a, group=TagGroup.USE, name="  ").full_clean()
        assert _codes(refused) == {"tag.name_blank"}
        with pytest.raises(IntegrityError, match="catalog_tag_name_not_blank"):
            Tag.objects.create(shop=shop_a, group=TagGroup.USE, name="")


def test_full_length_tag_words_with_spaces_around_are_kept(shop_a: Shop) -> None:
    # As for a product's name: the spaces are trimmed before the length is checked.
    name, synonym = "K" * 40, "t" * 40
    with shop_context(shop_a):
        tag = Tag(shop=shop_a, group=TagGroup.USE, name=f" {name} ", synonyms=[f" {synonym} "])
        tag.full_clean()

    assert (tag.name, tag.synonyms) == (name, [synonym])


def test_tag_synonyms_trimmed_and_once(shop_a: Shop) -> None:
    # The other words for the tag, which the search reads as the tag itself: "ticks" finds what Kupe finds. Tidied as a
    # product's other names are (tidy_words).
    with shop_context(shop_a):
        tag = Tag(shop=shop_a, group=TagGroup.USE, name="Kupe", synonyms=[" ticks", "", "Ticks", "kupe "])
        tag.full_clean()

    assert tag.synonyms == ["ticks", "kupe"]


def test_a_word_too_long_in_a_list_has_its_code(shop_a: Shop) -> None:
    # One word of a list a person types, too long: Django's own code for a list's word (item_invalid), filed under the
    # list's box, which the screens say in words (shared/error-codes.json), never "Msimbo: item_invalid".
    with shop_context(shop_a), pytest.raises(ValidationError) as refused:
        Tag(shop=shop_a, group=TagGroup.USE, name="Kupe", synonyms=["ticks", "t" * 41]).full_clean()

    assert {error.code for error in refused.value.error_dict["synonyms"]} == {"item_invalid"}
    assert "item_invalid" in _listed_with_sentences()


def test_tag_group_known(shop_a: Shop) -> None:
    # Only the four groups: a fifth would reach the laptops as a group no screen has words for.
    with shop_context(shop_a), pytest.raises(IntegrityError, match="catalog_tag_group_known"):
        Tag.objects.create(shop=shop_a, group="colour", name="Nyekundu")


def test_product_tagged_once(shop_a: Shop, lick: Product, tag_of: Callable[..., Tag]) -> None:
    # One row per product and tag: taken off and put back, the same row is switched on again, never a second one,
    # whose two switches would disagree.
    cattle = tag_of()
    with shop_context(shop_a):
        ProductTag.objects.create(shop=shop_a, product=lick, tag=cattle)

        with pytest.raises(IntegrityError, match="catalog_producttag_once"):
            ProductTag.objects.create(shop=shop_a, product=lick, tag=cattle, is_on=False)


def test_tags_and_their_links_are_never_deleted(shop_a: Shop, lick: Product, tag_of: Callable[..., Tag]) -> None:
    # Rule 7: a tag taken off a product is switched off, its row kept with who and when in its history (ADR-0036). The
    # trigger in the migration refuses a DELETE of a tag or a link, linked to or not.
    cattle = tag_of()
    unused = tag_of("Kupe", TagGroup.USE)
    with shop_context(shop_a):
        link = ProductTag.objects.create(shop=shop_a, product=lick, tag=cattle)
        with pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
            ProductTag.objects.filter(pk=link.pk).delete()
        with pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
            Tag.objects.filter(pk=unused.pk).delete()
