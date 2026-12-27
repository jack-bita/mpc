"""apps/inventory/selectors.py — what other code reads of the shop's stock (03 §5).

What is left of each product on one side's shelf (side_stock), for *Mzigo*, the office page (STK-10): the products a
page at a time, in the order of their names, each with its total and, for one that tracks lots, how many it holds and
when the first one ends.

    Dawa      Amitraz 12.5% 100 ml    4.1 L
              Ivermectin 1% 50 ml     1.4 L    2 lots, the first ends 18 Jan 2027

One product by itself, on its own page (product_stock): what each side holds of it, and under each side its lots, the
first to end on top.

    Ivermectin 1% 50 ml     Dawa    1.4 L       IVM-014   0.4 L   ends 18 Jan 2027
                                                IVM-021   1 L     ends 28 Jan 2028

And what expires soon (expiring_lots, STK-11): the lots near their date or past it, on every side the person sees, the
nearest on top.

    ALB-002   Albendazole 2.5% 1 L     Dawa    3 L      ended 20 Dec 2026    −7 days
    IVM-014   Ivermectin 1% 50 ml      Dawa    0.4 L    ends 21 Jan 2027     25 days

products_on_shelves(rows, sides): which products have a shelf there at all: those sold there now, and those no longer
sold whose goods are still on it.

Every number is a StockBalance's, the running total beside the stock book, which always equals the book's sum (S1); the
book itself is never added up here. In the product's base unit, with its vipimo beside it: the app writes "chupa 28",
by the one function *Uza* writes it with (stockText), so the two screens never part. No buying price, the product's or
a lot's: those are behind cost.view (02 §17).
"""

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.core.paginator import Paginator
from django.db.models import Count, Q, QuerySet, TextChoices, Window
from django.db.models.functions import Collate, Lower

from apps.catalog.models import Product, ProductSide, ProductStatus, SellingUnit, SellingUnitStatus
from apps.catalog.selectors import by_name, on_the_list, products_found, products_sold_on
from apps.core.settings_registry import EXPIRY_ALERT_DAYS
from apps.inventory.models import StockBalance
from apps.shops.models import Shop, Side
from apps.shops.selectors import get_setting


class NameOrder(TextChoices):
    # Panga's two orders (Jack, STK-10).
    A_TO_Z = "az", "A to Z"
    Z_TO_A = "za", "Z to A"


@dataclass(frozen=True)
class StockRow:
    # One line of Mzigo: a product, and what is left of it on the side asked about.
    id: uuid.UUID
    name: str
    # False for a product no longer sold there, or stopped altogether, whose goods are still on the shelf.
    sold_here: bool
    base_unit: str
    # The vipimo it is sold in now, which the app counts the stock in; the stopped ones are nobody's word for it.
    units: list[SellingUnit]
    quantity: Decimal
    # For a product that tracks lots: how many the shelf holds some of, and the nearest date among them; None when it
    # holds none, or when nobody could read the date of any.
    lots: int
    first_expiry: dt.date | None


@dataclass(frozen=True)
class StockPage:
    # One page of Mzigo's list, with what "1–10 kati ya 13" and ‹ › need.
    rows: list[StockRow]
    count: int
    page: int
    pages: int
    # Nothing held the typed text, and these only come close to it (products_found).
    close: bool


@dataclass(frozen=True)
class LotLeft:
    # What one side holds of one lot. Not what the lot cost: that is behind cost.view.
    id: uuid.UUID
    lot_number: str
    # None: nobody could read the date.
    expiry_date: dt.date | None
    quantity: Decimal


@dataclass(frozen=True)
class SideStock:
    # What one side holds of a product; its lots add up to its quantity, and a product without lots has none.
    id: uuid.UUID
    name: str
    sold_here: bool
    quantity: Decimal
    lots: list[LotLeft]


@dataclass(frozen=True)
class ProductStock:
    # One product's own page on Mzigo: the sides the person sees, and their total.
    id: uuid.UUID
    name: str
    base_unit: str
    units: list[SellingUnit]
    quantity: Decimal
    sides: list[SideStock]
    # Whether Bidhaa opens the product's page for this person, so Mzigo never links to a page that isn't there.
    on_bidhaa: bool


# How many lots the list of what expires soon answers at most. It has no pages: the nearest dates are the ones to act
# on, and as those leave the shelf the next ones come up. Without an end, a side whose owner set ten years would answer
# its whole shelf at once.
MOST_EXPIRING = 100


@dataclass(frozen=True)
class ExpiringLot:
    # One line of what expires soon: one lot, on one side's shelf. Not what the lot cost: that is behind cost.view.
    # The total's id, not the lot's: one lot of a product sold on two sides stands on both, as two lines.
    id: uuid.UUID
    product: uuid.UUID
    name: str
    side: str
    lot_number: str
    expiry_date: dt.date
    # 0 on the day printed on the box, which is still a good one; below 0 once that day is over (02 §15, item 12).
    days_left: int
    quantity: Decimal
    base_unit: str
    units: list[SellingUnit]


@dataclass(frozen=True)
class ExpiringLots:
    # The nearest MOST_EXPIRING of them, and how many there are in all, for Mzigo's button.
    rows: list[ExpiringLot]
    count: int


def products_on_shelves(rows: QuerySet[Product], sides: Collection[uuid.UUID] | None) -> QuerySet[Product]:
    """The products among `rows` with a shelf on one of `sides` at least; None: any side. Those sold there now, whatever
    is left of them; and those no longer sold, by the side or by the whole shop, while some is still there: eighteen
    bottles of a stopped product are still the shop's, and off the list nobody would know of them."""
    held = StockBalance.objects.exclude(quantity=0)
    if sides is not None:
        held = held.filter(location__side_id__in=sides)
    sold = products_sold_on(on_the_list(rows), sides)
    return rows.filter(Q(pk__in=sold.values("pk")) | Q(pk__in=held.values("product_id")))


def side_stock(
    rows: QuerySet[Product], *, side: uuid.UUID, typed: str, order: NameOrder, size: int, page: int
) -> StockPage:
    """What is left on `side`'s shelf of each product among `rows`, `size` of them, the `page`th so many. `typed`: only
    those the search finds, by *Bidhaa*'s own rules; "" for all. `rows` is what the person may see. A page past the end
    is the last one: the list may have got shorter since the page before it was read. A few questions to the database,
    the same number for ten products or a hundred. Read inside the shop."""
    found = products_found(products_on_shelves(rows, [side]), typed)
    pages = Paginator(by_name(found.products, backwards=order is NameOrder.Z_TO_A), size)
    # get_page, never page(): it answers the last page for one past the end, where page() would raise.
    shown = pages.get_page(page)
    return StockPage(
        rows=_stock_rows(list(shown.object_list), side),
        count=pages.count,
        page=shown.number,
        pages=pages.num_pages,
        close=found.close,
    )


def _stock_rows(products: Sequence[Product], side: uuid.UUID) -> list[StockRow]:
    # Each of `products` as a line, in their order: three queries for the page, never one per product.
    ids = [product.pk for product in products]
    sold = set(
        ProductSide.objects.filter(product_id__in=ids, side_id=side, sold_here=True).values_list(
            "product_id", flat=True
        )
    )
    units = _units_in_use(ids)
    # A lot sold out keeps its total at 0 for ever (STK-1), so those are left in the database: a drug would otherwise
    # bring every lot it ever had.
    held: dict[uuid.UUID, list[StockBalance]] = defaultdict(list)
    for total in (
        StockBalance.objects.filter(product_id__in=ids, location__side_id=side)
        .exclude(quantity=0)
        .select_related("batch")
    ):
        held[total.product_id].append(total)

    lines = []
    for product in products:
        totals = held[product.pk]
        # Only lots with something in them: one below 0 has no bottle whose date anyone could read.
        lots = [total.batch for total in totals if total.batch is not None and total.quantity > 0]
        lines.append(
            StockRow(
                id=product.pk,
                name=product.name,
                sold_here=product.status == ProductStatus.ACTIVE and product.pk in sold,
                # The code, already on the product's own row: `.base_unit` would fetch the unit once per product.
                base_unit=product.base_unit_id,
                units=units[product.pk],
                quantity=_sum(totals),
                lots=len(lots),
                first_expiry=min((lot.expiry_date for lot in lots if lot.expiry_date is not None), default=None),
            )
        )
    return lines


def product_stock(product: Product, *, sides: Collection[uuid.UUID] | None) -> ProductStock:
    """What is left of `product` on each of `sides`, the ones the person sees (None: every side), with its lots. A side
    is there if it sells the product now, or still holds some of it (products_on_shelves' rule, side by side). The total
    is of these sides alone: the shop's would tell a seller of one side what the other holds. Read inside the shop."""
    # Whether each side sells it, by the side's id. A side the product was never put on has no row, and holds none.
    offered = dict(ProductSide.objects.filter(product_id=product.pk).values_list("side_id", "sold_here"))
    held: dict[uuid.UUID, list[StockBalance]] = defaultdict(list)
    for total in (
        StockBalance.objects.filter(product_id=product.pk).exclude(quantity=0).select_related("batch", "location")
    ):
        held[total.location.side_id].append(total)

    active = product.status == ProductStatus.ACTIVE
    lines = []
    # The shop's sides, few, in their letters' order (D before F), as Bidhaa names them; one query.
    for side in Side.objects.order_by("code"):
        if sides is not None and side.pk not in sides:
            continue
        sold_here = active and offered.get(side.pk, False)
        if sold_here or side.pk in held:
            lines.append(
                SideStock(
                    id=side.pk,
                    name=side.name,
                    sold_here=sold_here,
                    quantity=_sum(held[side.pk]),
                    lots=_lots(held[side.pk]),
                )
            )
    return ProductStock(
        id=product.pk,
        name=product.name,
        base_unit=product.base_unit_id,
        units=_units_in_use([product.pk])[product.pk],
        quantity=sum((line.quantity for line in lines), Decimal(0)),
        sides=lines,
        # Bidhaa's own rule (products_sold_on), asked of the rows read above: a side the person sees sells it, or did
        # until the whole shop stopped it, whose page Bidhaa keeps under Zisizouzwa tena.
        on_bidhaa=any(sold and (sides is None or side in sides) for side, sold in offered.items()),
    )


def _lots(totals: Iterable[StockBalance]) -> list[LotLeft]:
    # The lots of one side, the first to end on top, as they should leave the shelf; one whose date nobody could read
    # last, since nothing says it is urgent. A side has one stock location in R1, so a lot has one total here. A lot
    # below 0 stays, or the lots would not add up to the side's number.
    lots = [
        LotLeft(
            id=total.batch.pk,
            lot_number=total.batch.lot_number,
            expiry_date=total.batch.expiry_date,
            quantity=total.quantity,
        )
        for total in totals
        if total.batch is not None
    ]
    return sorted(lots, key=lambda lot: (lot.expiry_date is None, lot.expiry_date or dt.date.max, lot.lot_number))


def expiring_lots(shop: Shop, *, sides: Collection[uuid.UUID] | None, today: dt.date) -> ExpiringLots:
    """The lots of `shop` that expire soon on `sides`, the ones the person sees (None: every side), and those that have
    expired already: the nearest date on top, so what must leave the shelf is read first (Jack, STK-11). Soon is each
    side's own rule on `today`, the shop's day: `expiry.alert_days`, 90 unless the owner changed it. Only lots with
    something left: a lot sold out has no bottle to look for, and one below 0 (D10) has none either. One whose date
    nobody could read is not here, as nothing says when it ends; its product's page says so. The same number of
    questions to the database however many lots. Read inside the shop."""
    # Each side with the last day that is near enough for it. Asked side by side, as a side may have a value of its own;
    # a shop has a handful. With no side to see, no lot: an empty Q would match every one of them.
    near = Q(pk__in=[])
    for side in Side.objects.order_by("code"):
        if sides is None or side.pk in sides:
            days = get_setting(EXPIRY_ALERT_DAYS, shop, side, on=today)
            near |= Q(location__side_id=side.pk, batch__expiry_date__lte=today + dt.timedelta(days=days))
    nearest = list(
        StockBalance.objects.filter(near, quantity__gt=0)
        # How many there are in all, on each line, counted before the cut to MOST_EXPIRING. In the same question as the
        # lines: asked by itself, a sale posted between the two could leave three lines under a count of four.
        .annotate(in_all=Window(Count("id")))
        .select_related("batch", "product", "location__side")
        # Then by name as Bidhaa orders names (SORT_NAME there), the lot's number, and the total's id: the page asks
        # again every minute, and lines of one date must not change places.
        .order_by("batch__expiry_date", Collate(Lower("product__name"), "C"), "batch__lot_number", "id")[:MOST_EXPIRING]
    )
    units = _units_in_use({total.product_id for total in nearest})
    rows = [
        ExpiringLot(
            id=total.pk,
            product=total.product_id,
            name=total.product.name,
            side=total.location.side.name,
            lot_number=total.batch.lot_number,
            expiry_date=total.batch.expiry_date,
            days_left=(total.batch.expiry_date - today).days,
            quantity=total.quantity,
            base_unit=total.product.base_unit_id,
            units=units[total.product_id],
        )
        for total in nearest
        # Always so, by the filter above; said again for mypy, as both may be empty on other rows.
        if total.batch is not None and total.batch.expiry_date is not None
    ]
    return ExpiringLots(rows=rows, count=nearest[0].in_all if nearest else 0)


def _units_in_use(products: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[SellingUnit]]:
    # Each product's vipimo not stopped, the counter's first pick first, then as they were added (the id is
    # time-ordered), so an answer reads the same each time.
    units: dict[uuid.UUID, list[SellingUnit]] = defaultdict(list)
    for unit in SellingUnit.objects.filter(product_id__in=products, status=SellingUnitStatus.ACTIVE).order_by(
        "-is_default", "id"
    ):
        units[unit.product_id].append(unit)
    return units


def _sum(totals: Iterable[StockBalance]) -> Decimal:
    # Exact, as Decimals are (rule 3); 0 for a shelf the product never reached.
    return sum((total.quantity for total in totals), Decimal(0))
