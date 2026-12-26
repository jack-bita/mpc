"""apps/catalog/selectors.py — the catalog's reads that the services, the API and the reports share (03 §5).

tags_of(product): the tags a product carries now, the links switched on (CAT-1). CAT-3's list and CAT-4's form read it,
and the tests that change a product send it back as it is. in_tag_order(rows): the shop's tags in that same order, for
Bidhaa mpya's form to tick (CAT-4). shop_tags(rows, by, held): the same, with whether the person may add one and change
one, for Lebo za duka (CAT-10).

price_on(unit, day): a selling unit's price on a day (CAT-2), the one rule of which row counts. A sale's server check
(SALE-2) and CAT-5's page read it; the laptops pick the same way from their copy (CAT-6).

buying_price(product, on, by): a product's buying price on a day (CAT-2), the same rule, behind cost.view. A sale's
posting copies it as the system (SALE-2), and CAT-5's page shows it to whoever holds the key.

products_found(rows, typed): the products a typed text finds, by name, other names and tags, in two passes (CAT-3, 03
§5.14): what holds the text, and only when nothing does, what comes close. The office's list (Bidhaa) reads it.

products_sold_on(rows, sides), on_the_list(rows) and product_lines(products, sides, today): the office's list of
products (Bidhaa, CAT-3): the products sold on a side the person sees, the active ones among them, and each as a box
shows it, its sides, its default unit and today's price.

by_name(rows, backwards): products A to Z or Z to A, the one order of names, Bidhaa's and Mzigo's (STK-10).

product_in_full(product, sides, today, by): one product as its own page shows it (CAT-4): its words, the sides the
person sees, its tags, and each active kipimo with today's retail, jumla and floor; and for Badilisha (CAT-9), whether
the person may change it and whether its base unit is kept, and for a stopped one, when it stopped and why; and for
its Sheets (CAT-11), each kipimo's version and the stopped ones apart, its rows on the sides the person sees, each with
whether they may change it, the sides they may put it on, and whether they may add a kipimo; and for its prices
(CAT-5), each kipimo's prices still to come, whether the person may change them, and the buying price, today's and
those to come, only to whoever holds cost.view, with whether they may set one.
price_history(product) and cost_history(product, by): Historia ya bei's two lists (CAT-5), every price of its vipimo
and every buying price, the second behind cost.view.
base_unit_fixed(product): whether its base unit is kept (a kipimo, a buying price or a stock line counts in it), the
one answer the page and change_product both read.
batches_fixed(product): whether it keeps tracking batches or not, once its stock has moved (STK-1).
"""

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.contrib.postgres.search import TrigramWordSimilarity
from django.db.models import Q, QuerySet, Value
from django.db.models.functions import Collate, Lower

from apps.catalog.models import (
    Price,
    Product,
    ProductCost,
    ProductSide,
    ProductStatus,
    ProductTag,
    SellingUnit,
    SellingUnitStatus,
    Tag,
)
from apps.catalog.permissions import may_add_tags, may_change_tags, may_on_every_side, require_on_every_side
from apps.control.models import AuditAction, AuditEvent
from apps.core.links import link_type_of
from apps.core.permissions import HeldPermissions, Permission
from apps.core.search import Fold, SearchWords
from apps.core.tenancy import ALL_SHOPS, ShopMismatch, current_shop
from apps.people.models import StaffMember
from apps.people.permissions import held_permissions
from apps.shops.models import Side

# Which dated row counts, first: the latest day that has started, then the row written last on that day, then the id,
# which is time-ordered (UUIDv7), for two rows written in the same instant (02 §6). One order for a price and a buying
# price, here, so price_on and the list (product_lines) can never pick different rows.
LATEST_FIRST = ("-effective_from", "-created_at", "-id")

# The order a product's tags and the shop's are read in: by group, then by name, which is unique in its group (Tag's
# rule), so the form and the product's page show them the same way each time.
TAG_ORDER = ("group", "name")


def tags_of(product: Product) -> list[Tag]:
    """The tags `product` carries: its links switched on, never those taken off (rule 7 keeps them, switched off). In
    group order, then by name, so a form shows them the same way each time. Read inside the product's shop."""
    carried = ProductTag.objects.filter(product_id=product.pk, is_on=True).values("tag_id")
    return list(Tag.objects.filter(pk__in=carried).order_by(*TAG_ORDER))


def in_tag_order(rows: QuerySet[Tag]) -> QuerySet[Tag]:
    """The tags given, by group, then by name (TAG_ORDER), as tags_of reads a product's: what Bidhaa mpya's form ticks
    (CAT-4). The route hands in the shop's, kept to whoever sees a side."""
    return rows.order_by(*TAG_ORDER)


@dataclass(frozen=True)
class ShopTags:
    """The shop's Lebo as Lebo za duka shows them (CAT-10): every tag in TAG_ORDER, and whether the person may add one
    (+ Ongeza lebo) and change one (each Badilisha), from the services' own rules."""

    tags: list[Tag]
    may_add: bool
    may_change: bool


def shop_tags(rows: QuerySet[Tag], *, by: StaffMember, held: HeldPermissions) -> ShopTags:
    """The tags given, in TAG_ORDER, with what `by` may do: add_tag's rule and change_tag's, asked through the same
    functions they ask (may_add_tags, may_change_tags), never a copy, so a button and a refusal can't disagree. `held`:
    `by`'s keys, read once by the route, for both questions. The route hands in the shop's, kept to whoever sees a
    side."""
    return ShopTags(
        tags=list(in_tag_order(rows)),
        may_add=may_add_tags(by, held=held),
        may_change=may_change_tags(by, by.shop_id, held=held),
    )


def price_on(unit: SellingUnit, day: dt.date) -> Price | None:
    """The price of `unit` on `day`, a shop's day: the latest row that has started by then, and of two rows on one day,
    the one written last, so a typo fixed this morning reads the fix (02 §6, 03 §9). None when no price has started: a
    unit with no price is never given a guessed one. Read inside the unit's shop. LATEST_FIRST, the same order as
    get_setting's (apps/shops/selectors.py)."""
    rows = Price.objects.filter(selling_unit_id=unit.pk, effective_from__lte=day)
    return rows.order_by(*LATEST_FIRST).first()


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
    return rows.order_by(*LATEST_FIRST).first()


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


def products_sold_on(rows: QuerySet[Product], sides: Collection[uuid.UUID] | None) -> QuerySet[Product]:
    """The products among `rows` sold on one of `sides` at least (`sold_here`), the sides a person sees: a product has
    no one side, so it shows to whoever sees a side it is sold on, and one on both sides shows on both (CAT-1's note,
    CAT-3). None: every side, as for an owner. A product taken off every side is sold nowhere, and shows to nobody."""
    sold = ProductSide.objects.filter(sold_here=True)
    if sides is not None:
        sold = sold.filter(side_id__in=sides)
    return rows.filter(pk__in=sold.values_list("product_id", flat=True))


def on_the_list(rows: QuerySet[Product]) -> QuerySet[Product]:
    """The products among `rows` that Bidhaa lists: the active ones. An archived product leaves the lists and every
    side's counter, and keeps its history (02 §6); CAT-9 shows them in a list of their own (stopped), with Rudisha."""
    return rows.filter(status=ProductStatus.ACTIVE)


# What products are put in order by: the name in small letters, so "amitraz" sits beside "Amoxicillin", never after
# every capital. In the "C" collation, the order of the letters' codes: the same on every computer, as the database's
# own may differ (the laptop's PostgreSQL and the demo's sort capitals apart differently). A letter with an accent sorts
# after z there ("Éclair" after "Zinc"), rare in a shop's Swahili and English names. Worked out by PostgreSQL. One for
# Bidhaa's pages (ProductPage, CAT-3) and for by_name, so the two lists never part.
SORT_NAME = Collate(Lower("name"), "C")


def by_name(rows: QuerySet[Product], *, backwards: bool = False) -> QuerySet[Product]:
    """`rows` A to Z by name, or Z to A (`backwards`), in Bidhaa's order (SORT_NAME), for Mzigo (STK-10). The id keeps
    one order between two of the same name, which a stopped product and a new one may share."""
    return rows.order_by(SORT_NAME.desc(), "-id") if backwards else rows.order_by(SORT_NAME.asc(), "id")


@dataclass(frozen=True)
class ProductLine:
    # One box of Bidhaa (CAT-3): the product's own words, the names of the sides it is sold on that the person sees,
    # and its default selling unit with today's retail price, each None while it has none. Names, not ids: the page
    # only shows them. Never a buying price (02 §17): those are CAT-5's, behind cost.view.
    id: uuid.UUID
    name: str
    other_names: list[str]
    sides: list[str]
    unit: str | None
    retail: Decimal | None
    # CAT-8: the photo it shows, by its id, which the box opens through the product's own route; None for none.
    photo: uuid.UUID | None


def prices_on(units: Iterable[SellingUnit], day: dt.date) -> dict[uuid.UUID, Price]:
    """Each of `units`' price on `day`, a shop's day, by its unit's id, in one query, never one per unit: the same row
    price_on picks (LATEST_FIRST), as PostgreSQL's DISTINCT ON keeps the first row of each unit in that order. A unit
    with no price started by then is left out; a price from a day to come waits for its day. Bidhaa's boxes (CAT-3) and
    a product's page (CAT-4) read it. Read inside the units' shop."""
    started = Price.objects.filter(selling_unit_id__in=[unit.pk for unit in units], effective_from__lte=day)
    return {
        price.selling_unit_id: price
        for price in started.order_by("selling_unit_id", *LATEST_FIRST).distinct("selling_unit_id")
    }


def prices_to_come(units: Iterable[SellingUnit], day: dt.date) -> dict[uuid.UUID, list[PriceToCome]]:
    """Each of `units`' prices that start after `day`, a shop's day, by its unit's id, nearest day first, in one query:
    Monday's raise under the bag (CAT-5). Of two rows for one day to come, the one written last, as it is the one that
    will count on that day (LATEST_FIRST): a coming price taken back by one more for its day shows the taking back. A
    unit with none is left out. Read inside the units' shop."""
    coming = Price.objects.filter(selling_unit_id__in=[unit.pk for unit in units], effective_from__gt=day)
    # DISTINCT ON keeps the first row of each unit and day, in this order: the row written last on that day, as
    # LATEST_FIRST picks it once the day comes; the days themselves nearest first, as the page lists them.
    rows = coming.order_by("selling_unit_id", "effective_from", *LATEST_FIRST[1:]).distinct(
        "selling_unit_id", "effective_from"
    )
    found: dict[uuid.UUID, list[PriceToCome]] = defaultdict(list)
    for price in rows:
        found[price.selling_unit_id].append(
            PriceToCome(effective_from=price.effective_from, retail=price.retail, jumla=price.jumla, floor=price.floor)
        )
    return found


def product_lines(
    products: Sequence[Product], *, sides: Collection[uuid.UUID] | None, today: dt.date
) -> list[ProductLine]:
    """Each of `products` as a box shows it, in their order: three queries for the whole page, however many products
    are on it, never one per box: their sides, their default units, and those units' prices on `today`, a shop's day.
    `sides`: the sides the person sees, None for every side; a box names only those, as a side someone doesn't see
    isn't shown to exist (PPL-5). Read inside the products' shop."""
    ids = [product.pk for product in products]
    side_names = _side_names(ids, sides)

    # The default unit, the counter's first pick: one per product, and never archived (SellingUnit's rules, CAT-2).
    units = {unit.product_id: unit for unit in SellingUnit.objects.filter(product_id__in=ids, is_default=True)}

    # Each default unit's price on `today`, in one query (prices_on).
    retail = {unit_id: price.retail for unit_id, price in prices_on(units.values(), today).items()}

    lines = []
    for product in products:
        unit = units.get(product.pk)
        lines.append(
            ProductLine(
                id=product.pk,
                name=product.name,
                other_names=list(product.other_names),
                sides=side_names[product.pk],
                unit=None if unit is None else unit.name,
                retail=None if unit is None else retail.get(unit.pk),
                photo=product.photo_id,
            )
        )
    return lines


def _side_names(ids: Sequence[uuid.UUID], sides: Collection[uuid.UUID] | None) -> dict[uuid.UUID, list[str]]:
    # The names of the sides each product is sold on that the person sees (`sides`, None for every side), in one
    # query, in their letters' order (D before F), so a line reads the same each time. A stopped product keeps its
    # rows as they were (archive_product), so this names the sides it was sold on when it stopped too (CAT-9).
    sold = ProductSide.objects.filter(product_id__in=ids, sold_here=True).select_related("side").order_by("side__code")
    if sides is not None:
        sold = sold.filter(side_id__in=sides)
    side_names: dict[uuid.UUID, list[str]] = defaultdict(list)
    for row in sold:
        side_names[row.product_id].append(row.side.name)
    return side_names


def stopped(rows: QuerySet[Product]) -> QuerySet[Product]:
    """The products among `rows` that Zisizouzwa tena lists (CAT-9): the archived ones, each with Rudisha."""
    return rows.filter(status=ProductStatus.ARCHIVED)


@dataclass(frozen=True)
class StoppedLine:
    # One line of Zisizouzwa tena (CAT-9): the product's name, the sides it was sold on that the person sees, and when
    # it stopped and why, from its last Acha kuuza's audit line; both None for one archived with no line.
    id: uuid.UUID
    name: str
    sides: list[str]
    stopped_at: dt.datetime | None
    stopped_reason: str | None


def stopped_lines(products: Sequence[Product], *, sides: Collection[uuid.UUID] | None) -> list[StoppedLine]:
    """Each of `products` as Zisizouzwa tena shows it, in their order: two queries for the whole page, never one per
    line: their sides (as a box names them) and their last stops, PostgreSQL's DISTINCT ON keeping each product's
    newest Acha kuuza line. Read inside the products' shop."""
    if not products:
        return []
    ids = [product.pk for product in products]
    side_names = _side_names(ids, sides)
    stops = {
        line.subject_id: line
        for line in AuditEvent.objects.filter(
            # Every product shares one type code: the first row names it, as link_type_of reads a row.
            subject_type=link_type_of(products[0]),
            subject_id__in=ids,
            action=AuditAction.PRODUCT_ARCHIVE,
        )
        .order_by("subject_id", "-created_at", "-id")
        .distinct("subject_id")
    }
    lines = []
    for product in products:
        stop = stops.get(product.pk)
        lines.append(
            StoppedLine(
                id=product.pk,
                name=product.name,
                sides=side_names[product.pk],
                stopped_at=None if stop is None else stop.created_at,
                stopped_reason=None if stop is None else stop.reason,
            )
        )
    return lines


@dataclass(frozen=True)
class SideSeen:
    # A side the product is sold on, as its page names it: the id, which CAT-9's form sends back, and the shop's name.
    id: uuid.UUID
    name: str


@dataclass(frozen=True)
class PriceToCome:
    # A kipimo's price that hasn't started yet, as its page shows it under today's (CAT-5): "Kuanzia 21 Des: TSh
    # 68,000 · jumla 65,000 · chini 63,000". The row that will count on its day.
    effective_from: dt.date
    retail: Decimal
    jumla: Decimal | None
    floor: Decimal | None


@dataclass(frozen=True)
class CostOnADay:
    # A buying price per base unit and the day it starts (CAT-5): "TSh 1,100 kwa kilo".
    effective_from: dt.date
    cost: Decimal


@dataclass(frozen=True)
class Buying:
    # The Bei ya kununua card (CAT-5): today's buying price, None while none has started (unknown, never a guess,
    # ADR-0011), and those to come, nearest first. Only ever made for someone with cost.view (02 §17).
    today: CostOnADay | None
    coming: list[CostOnADay]


@dataclass(frozen=True)
class UnitToday:
    # One kipimo as the product's page shows it (CAT-4): its words, its size in the base unit, whether it is weighed and
    # the counter's first pick, and its prices on the day read, each None while none has started. Its version, which
    # its Sheet sends back (CAT-11, 02 §1).
    id: uuid.UUID
    version: int
    name: str
    word_one: str
    word_many: str
    factor: Decimal
    is_weighed: bool
    is_default: bool
    retail: Decimal | None
    jumla: Decimal | None
    floor: Decimal | None
    # CAT-5: its prices still to come, nearest day first; empty for none.
    coming: list[PriceToCome]


@dataclass(frozen=True)
class SideRow:
    # The product's row on one side, as its page's Pande card shows it (CAT-11): the side, whether it sells it there
    # (a row switched off stays, as haiuzwi hapa, rule 7), its shelf label and when to buy more, the version its Sheet
    # sends back (02 §1), and whether the person reading may change this row: product.manage on this side alone, as a
    # side's shelf is that side's business (Jack, CAT-1: B). The reorder amount rides along, which the Sheet doesn't
    # show, so a change sends it back as it was.
    id: uuid.UUID
    version: int
    side_id: uuid.UUID
    side_name: str
    sold_here: bool
    shelf_label: str
    reorder_level: Decimal | None
    reorder_qty: Decimal | None
    may_change: bool


@dataclass(frozen=True)
class ProductInFull:
    # One product as its own page shows it (CAT-4), and as CAT-9's Badilisha will open it: `version` is what an edit
    # sends back (02 §1). A buying price only in `buying`, and only to whoever holds cost.view (CAT-5, 02 §17).
    id: uuid.UUID
    version: int
    name: str
    other_names: list[str]
    base_unit: str
    tracks_batches: bool
    prescription_only: bool
    status: str
    sides: list[SideSeen]
    tags: list[Tag]
    units: list[UnitToday]
    # CAT-11: its stopped kipimo, under Vilivyoachwa, each Sheet with Rudisha; in the order they were added.
    stopped_units: list[UnitToday]
    # CAT-11: its row on each side the person sees, switched off too, in the sides' letters' order.
    side_rows: list[SideRow]
    # CAT-11: the sides + Weka upande offers: no row of the product's there yet, and product.manage held there.
    sides_to_put_on: list[SideSeen]
    # CAT-9: whether the person holds product.manage on every side it is sold on, so the page shows Badilisha, Acha
    # kuuza or Rudisha only to whoever they would let through. The screen can't tell alone: it sees only the sides the
    # person sees, and the product may be on one more.
    may_change: bool
    # CAT-11: whether + Ongeza kipimo shows: product.manage and price.change on every side it is sold on, as the Sheet
    # types a price.
    may_add_unit: bool
    # CAT-9: whether its base unit is kept (product.base_unit_fixed), so Badilisha shows it as words, not a box.
    base_unit_fixed: bool
    # CAT-9: for a stopped product, when it stopped and why, as its page says above Rudisha; None while it is sold.
    stopped_at: dt.datetime | None
    stopped_reason: str | None
    # CAT-8: the photo it shows, by its id, opened through the product's own route; None for none.
    photo: uuid.UUID | None
    # CAT-5: whether Badilisha bei shows: price.change on every side it is sold on, as change_prices asks.
    may_change_prices: bool
    # CAT-5: the Bei ya kununua card, only for someone with cost.view on every side it is sold on, as buying_price
    # asks; None for anyone else, so the amount is in nothing they are sent (02 §17), not merely hidden by the screen.
    buying: Buying | None
    # CAT-5: whether the card's Badilisha shows: cost.view and price.change on every side, as set_cost asks.
    may_set_cost: bool


def price_history(product: Product) -> QuerySet[Price]:
    """Every price row of `product`'s vipimo, stopped ones too, for Historia ya bei (CAT-5): what the bag cost on any
    day, who set it and why. Unordered: the route's pages put them newest day first (HistoryPage). Each row with its
    kipimo and its setter loaded, so a page of 50 costs one query. Prices are no secret: whoever sees the product sees
    them, as today's are on Bidhaa. Read inside the product's shop."""
    return Price.objects.filter(selling_unit__product_id=product.pk).select_related("selling_unit", "created_by")


def cost_history(product: Product, *, by: StaffMember | None) -> QuerySet[ProductCost]:
    """Every buying price of `product`, for Historia ya bei's second list (CAT-5), with where it came from and who set
    it. `by`: who asks, with cost.view on every side the product is sold on, as buying_price asks: PermissionDenied
    without it, before any row is read (02 §17); None for the system. Unordered, as price_history. Read inside the
    product's shop."""
    require_on_every_side(by, product, keys=(Permission.COST_VIEW,))
    return ProductCost.objects.filter(product_id=product.pk).select_related("created_by")


def base_unit_fixed(product: Product) -> bool:
    """Whether `product`'s base unit is kept: once a selling unit, an archived one too, whose old prices still say
    "per bag of 50 kg", or a buying price counts in it (Jack: A, CAT-2's review), or a line of its stock is in the book
    (S2, STK-1's review). Pumba counted in kg has "Mfuko 50 kg", 50 of them: switched to litres, the bag would silently
    be 50 L, and 500 kg in the book 500 L. A product the system adds with no selling unit (the demo seed, a command) can
    still have stock, so the book counts too. Read by change_product under the product's lock, which every action that
    adds any of the three holds, and by its page for Badilisha (CAT-9)."""
    return (
        SellingUnit.objects.filter(product_id=product.pk).exists()
        or ProductCost.objects.filter(product_id=product.pk).exists()
        or batches_fixed(product)
    )


def batches_fixed(product: Product) -> bool:
    """Whether `product`'s `tracks_batches` is kept: once a line of its stock is in the book (STK-1, S3). Switched on,
    its old lines with no lot would break S3; switched off, its lots' totals would stay with nobody to sell them. Read
    by change_product under the product's lock, which every posting of its stock takes too (post_movements), so no
    first line comes between. Through the product's own link back to its lines (`stock_movements`), as the stock book
    is a layer above and this app may not import it (03 §5.1); read through its table's guarded manager, inside the
    product's shop."""
    return product.stock_movements.exists()


def product_in_full(
    product: Product, *, sides: Collection[uuid.UUID] | None, today: dt.date, by: StaffMember | None
) -> ProductInFull:
    """`product` as its own page shows it (CAT-4): a few queries, whatever the number of its sides, tags and units. Its
    sides: those it is sold on that the person sees (`sides`, None for every side), as Bidhaa's box names them, a side
    someone doesn't see not shown to exist (PPL-5); its rows on them, switched off too, each with whether `by` may
    change it, and the sides it could go on (CAT-11). Its tags as tags_of reads them. Its active units, the default
    first, then in the order they were added (their ids are time-ordered, UUIDv7), each with its prices on `today`, a
    shop's day; its archived ones apart, as the counter no longer sells by them (CAT-11). `by`: who reads it, for what
    they may do; None for the system or the superuser, who may. Read inside the product's shop."""
    # Every row of the product, those the person doesn't see too: a side it is on already is no side to put it on,
    # whether or not the person sees it.
    rows = list(ProductSide.objects.filter(product_id=product.pk).select_related("side").order_by("side__code"))
    seen = [row for row in rows if sides is None or row.side_id in sides]
    # The person's keys, read once, for each row's may_change, the sides to offer, and the page's two may_; the system
    # may everywhere.
    held = None if by is None else held_permissions(by)

    def may_manage_on(side_id: uuid.UUID) -> bool:
        return held is None or Permission.PRODUCT_MANAGE in held.on(side_id)

    # Whether the product is still sold on a side the person sees: the side routes find a row only then (their
    # base_rows), so a row of a product gone from every side they see is no longer theirs to change. Jack, CAT-11's
    # review (B): an Order writer on Vyakula alone takes the lick off Vyakula, Dawa still selling it; the answer then
    # offers them no Rudisha the route would refuse, and the screen takes them back to Bidhaa.
    still_theirs = any(row.sold_here for row in seen)

    on_a_side = {row.side_id for row in rows}
    all_units = list(SellingUnit.objects.filter(product_id=product.pk).order_by("-is_default", "id"))
    prices = prices_on(all_units, today)
    coming = prices_to_come(all_units, today)
    units = [
        _unit_today(unit, prices.get(unit.pk), coming.get(unit.pk, []))
        for unit in all_units
        if unit.status == SellingUnitStatus.ACTIVE
    ]
    stopped_units = [
        _unit_today(unit, prices.get(unit.pk), coming.get(unit.pk, []))
        for unit in all_units
        if unit.status == SellingUnitStatus.ARCHIVED
    ]
    # The buying price through the one rule buying_price asks, handed the keys read above, so the page still reads
    # them once; and read only once the answer is yes, so nobody else's visit ever holds the amount.
    sees_cost = may_on_every_side(by, product, keys=(Permission.COST_VIEW,), held=held)
    stop = _last_stop(product) if product.status == ProductStatus.ARCHIVED else None
    return ProductInFull(
        id=product.pk,
        version=product.version,
        name=product.name,
        other_names=list(product.other_names),
        base_unit=product.base_unit_id,
        tracks_batches=product.tracks_batches,
        prescription_only=product.prescription_only,
        status=product.status,
        # In their letters' order (D before F), as a box names them.
        sides=[SideSeen(id=row.side_id, name=row.side.name) for row in seen if row.sold_here],
        tags=tags_of(product),
        units=units,
        stopped_units=stopped_units,
        side_rows=[
            SideRow(
                id=row.pk,
                version=row.version,
                side_id=row.side_id,
                side_name=row.side.name,
                sold_here=row.sold_here,
                shelf_label=row.shelf_label,
                reorder_level=row.reorder_level,
                reorder_qty=row.reorder_qty,
                may_change=still_theirs and may_manage_on(row.side_id),
            )
            for row in seen
        ],
        # The shop's sides, few, in their letters' order; one query.
        sides_to_put_on=[
            SideSeen(id=side.pk, name=side.name)
            for side in Side.objects.order_by("code")
            if side.pk not in on_a_side and may_manage_on(side.pk)
        ],
        # Through the one rule the services ask, handed the keys read above, so the page reads them once.
        may_change=may_on_every_side(by, product, keys=(Permission.PRODUCT_MANAGE,), held=held),
        may_add_unit=may_on_every_side(
            by, product, keys=(Permission.PRODUCT_MANAGE, Permission.PRICE_CHANGE), held=held
        ),
        base_unit_fixed=base_unit_fixed(product),
        stopped_at=None if stop is None else stop.created_at,
        stopped_reason=None if stop is None else stop.reason,
        photo=product.photo_id,
        may_change_prices=may_on_every_side(by, product, keys=(Permission.PRICE_CHANGE,), held=held),
        buying=_buying(product, today) if sees_cost else None,
        may_set_cost=sees_cost
        and may_on_every_side(by, product, keys=(Permission.COST_VIEW, Permission.PRICE_CHANGE), held=held),
    )


def _buying(product: Product, today: dt.date) -> Buying:
    # The Bei ya kununua card's rows, by buying_price's own order (LATEST_FIRST), for a caller who has asked cost.view
    # already: today's, the latest that has started, and those to come, the row written last on each day, nearest
    # first, as a kipimo's coming prices are read.
    rows = ProductCost.objects.filter(product_id=product.pk)
    started = rows.filter(effective_from__lte=today).order_by(*LATEST_FIRST).first()
    coming = (
        rows.filter(effective_from__gt=today).order_by("effective_from", *LATEST_FIRST[1:]).distinct("effective_from")
    )
    return Buying(
        today=None if started is None else CostOnADay(effective_from=started.effective_from, cost=started.cost),
        coming=[CostOnADay(effective_from=row.effective_from, cost=row.cost) for row in coming],
    )


def _last_stop(product: Product) -> AuditEvent | None:
    # When a stopped product stopped and why: its last Acha kuuza's audit line (02 §13), which keeps who, when and why,
    # never changed (ADR-0021). The last, as a product stopped, brought back and stopped again shows why it stopped
    # this time. None for a product archived by hand, with no line: its page then says only that it is stopped.
    return (
        AuditEvent.objects.filter(
            subject_type=link_type_of(product), subject_id=product.pk, action=AuditAction.PRODUCT_ARCHIVE
        )
        .order_by("-created_at", "-id")
        .first()
    )


def _unit_today(unit: SellingUnit, price: Price | None, coming: list[PriceToCome]) -> UnitToday:
    return UnitToday(
        id=unit.pk,
        version=unit.version,
        name=unit.name,
        word_one=unit.word_one,
        word_many=unit.word_many,
        factor=unit.factor,
        is_weighed=unit.is_weighed,
        is_default=unit.is_default,
        retail=None if price is None else price.retail,
        jumla=None if price is None else price.jumla,
        floor=None if price is None else price.floor,
        coming=coming,
    )
