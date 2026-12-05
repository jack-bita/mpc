"""apps/catalog/selectors.py — the catalog's reads that the services, the API and the reports share (03 §5).

tags_of(product): the tags a product carries now, the links switched on (CAT-1). CAT-3's list and CAT-4's form read it,
and the tests that change a product send it back as it is.

price_on(unit, day): a selling unit's price on a day (CAT-2), the one rule of which row counts. A sale's server check
(SALE-2) and CAT-5's page read it; the laptops pick the same way from their copy (CAT-6).

buying_price(product, on, by): a product's buying price on a day (CAT-2), the same rule, behind cost.view. A sale's
posting copies it as the system (SALE-2), and CAT-5's page shows it to whoever holds the key.

products_found(rows, typed): the products a typed text finds, by name, other names and tags, in two passes (CAT-3, 03
§5.14): what holds the text, and only when nothing does, what comes close. The office's list (Bidhaa) reads it.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from django.contrib.postgres.search import TrigramWordSimilarity
from django.db.models import Q, QuerySet, Value

from apps.catalog.models import Price, Product, ProductCost, ProductTag, SellingUnit, Tag
from apps.catalog.permissions import require_on_every_side
from apps.core.permissions import Permission
from apps.core.search import Fold, SearchWords
from apps.core.tenancy import ALL_SHOPS, ShopMismatch, current_shop
from apps.people.models import StaffMember


def tags_of(product: Product) -> list[Tag]:
    """The tags `product` carries: its links switched on, never those taken off (rule 7 keeps them, switched off). In
    group order, then by name, so a form shows them the same way each time. Read inside the product's shop."""
    carried = ProductTag.objects.filter(product_id=product.pk, is_on=True).values("tag_id")
    return list(Tag.objects.filter(pk__in=carried).order_by("group", "name"))


def price_on(unit: SellingUnit, day: dt.date) -> Price | None:
    """The price of `unit` on `day`, a shop's day: the latest row that has started by then, and of two rows on one day,
    the one written last, so a typo fixed this morning reads the fix (02 §6, 03 §9). None when no price has started: a
    unit with no price is never given a guessed one. Read inside the unit's shop. The same order as get_setting's
    (apps/shops/selectors.py): the day, then when the row was written, then its id, which is time-ordered (UUIDv7), for
    two rows written in the same instant."""
    rows = Price.objects.filter(selling_unit_id=unit.pk, effective_from__lte=day)
    return rows.order_by("-effective_from", "-created_at", "-id").first()


def buying_price(product: Product, *, on: dt.date, by: StaffMember | None) -> ProductCost | None:
    """What `product` cost the shop per base unit on `on`, a shop's day: the latest row that has started, the one
    written last on its day, as price_on reads a price. None when none has started: unknown (ADR-0011), never a guess.
    `by`: who asks, with cost.view on every side the product is sold on, as its buying price is the same on each (Jack,
    CAT-1: B); PermissionDenied without it, so a seller or a loader never reads one (spec §6). None for the system, as a
    sale's posting copies it (SALE-2). Read inside the product's shop."""
    # T1: a person of another shop is a bug in the calling code, never a person's mistake, as in the services. And the
    # product's shop is the one open: read through the shop guard, another shop's product finds no row, which would
    # say "unknown" quietly, and a sale's posting would keep a line with no buying price, unseen (ADR-0022).
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("buying_price was given a person of another shop.")
    open_shop = current_shop()  # raises NoShopSelected when no shop is open
    if open_shop is not ALL_SHOPS and open_shop != product.shop_id:
        raise ShopMismatch("buying_price was given a product of another shop than the one open.")
    # Who may, before any row is read.
    require_on_every_side(by, product, keys=(Permission.COST_VIEW,))
    rows = ProductCost.objects.filter(product_id=product.pk, effective_from__lte=on)
    return rows.order_by("-effective_from", "-created_at", "-id").first()


# How alike a product's or a tag's words must be to the typed text to come close, from 0 (nothing alike) to 1: pg_trgm's
# word_similarity, the share of the typed text's trigrams found together in one stretch of the words. "pmba" against
# "pumba ya mahindi" is 0.4: a letter missing. A little below it, so a float's rounding never drops that case. It is
# low: "kupe" against "chakula cha kuku" is 0.4 too, which is why the close pass runs only when nothing holds the text.
CLOSE_ENOUGH = 0.35


@dataclass(frozen=True)
class Found:
    """What a search found: the products, still a query the caller orders and pages, and whether they only came close
    (nothing held the typed text), which the page says, so nobody takes "Pumba" for what "pmba" meant without seeing."""

    products: QuerySet[Product]
    close: bool


def products_found(rows: QuerySet[Product], typed: str) -> Found:
    """The products among `rows` that `typed` finds (CAT-3, 03 §5.14). A product is found by its own words, its name
    and other names, or by the words of a tag switched on for it, its name and synonyms: "kupe" finds every product
    tagged Kupe. Both the words and the typed text are folded first, lower case and no accents (apps/core/search.py).
    First, the products whose words hold the text; only when none does, those whose words come close (CLOSE_ENOUGH),
    said by `close`. Blank: every row, as an empty search box asks for no search. `rows` is what the caller may show
    (the person's sides, the active products): the search narrows it and never adds a row. Read inside the shop."""
    typed = typed.strip()
    if not typed:
        return Found(rows, close=False)
    # The typed text, folded inside PostgreSQL by the very function the words are, never in Python.
    asked = Fold(Value(typed))
    # The very expressions catalog's 0007 indexes (Product.Meta, Tag.Meta): an index helps only a query that names it.
    # alias(), not annotate(): the words are filtered on and never sent back.
    own_words = SearchWords("name", "other_names")
    tag_words = SearchWords("name", "synonyms")

    # First pass: the words hold the text. `contains` is SQL's LIKE '%…%', which a trigram index serves; Django
    # escapes the % and _ in what was typed, so they are letters, never "any letters" (test_percent_and_underscore_…).
    holding = Product.objects.alias(words=own_words).filter(words__contains=asked).values("pk")
    tags_holding = Tag.objects.alias(words=tag_words).filter(words__contains=asked)
    exact = rows.filter(Q(pk__in=holding) | Q(pk__in=_carrying(tags_holding)))
    if exact.exists():
        return Found(exact, close=False)

    # Second pass, only when the first found nothing: the words come close. It reads every row: pg_trgm's own operator
    # (%>) could use the index, but its bar is a setting of the database session, which only SQL typed by hand could
    # set, and this pass is rare, over a shop's few thousand products at most.
    # word_similarity(typed, words). django-stubs types its first argument as a str, but Django takes an expression
    # there as it is and wraps only a str in Value (TrigramWordBase.__init__): the folded text goes in, as above.
    tag_likeness = TrigramWordSimilarity(asked, tag_words)  # type: ignore[arg-type]
    own_likeness = TrigramWordSimilarity(asked, own_words)  # type: ignore[arg-type]
    near = Tag.objects.alias(likeness=tag_likeness).filter(likeness__gte=CLOSE_ENOUGH)
    close = rows.alias(likeness=own_likeness).filter(Q(likeness__gte=CLOSE_ENOUGH) | Q(pk__in=_carrying(near)))
    return Found(close, close=True)


def _carrying(tags: QuerySet[Tag]) -> QuerySet[ProductTag, uuid.UUID]:
    # The ids of the products that carry one of `tags`, switched on: a tag taken off a product finds it no more (rule 7
    # keeps the link, switched off). The (shop, tag) index serves it (ProductTag.Meta).
    return ProductTag.objects.filter(is_on=True, tag__in=tags.values("pk")).values_list("product_id", flat=True)
