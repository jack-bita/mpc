"""apps/demo/goods.py — the goods on the demo shop's shelves (DATA-9): what each side holds on the demo's first day, the
new goods of each Monday since, and the medicines' lots with the days they expire.

    1 Nov, the demo's first day   Pumba ya mahindi   30 bags on Vyakula's shelf   (opening)
    each Monday since             + 12 bags          as the lorry brings them     (receipt)

Without them every product starts at 0 and goes below it with its first sale (ADR-0010), so *Uza*'s "Mzigo" says
nothing true, and the office's stock pages, *Mzigo* (STK-10) and the expiry list (STK-11), would have nothing to show.

Counted here in each product's first kipimo, as a shop counts its shelf ("30 bags"), and posted in its base unit, as the
stock book keeps it (S2: 1,500 kg). Made up, as everything on the demo is (rule 10): no real shop's stock. The weekly
goods are about what the demo sells in a week (WANTED, apps/demo/past_sales.py), and the first day's carry the shelf
through its busiest weeks, so it never runs short and never fills the shop.

The five products that track lots (S3) get theirs once, on the first day, and no more: nobody can sell one before
SALE-8, so more would only pile up. Their expiry dates are counted from the day the demo is made, not the first day, so
on any morning one lot expired a week ago, one has less than 30 days left and one less than 90, for the expiry list
(STK-11).

Posted by the system through the stock's own services (find_or_add_batch, post_movements, STK-1), never by writing
rows, so the book and its totals agree as a real shop's do, and the laptops hear of each total (STK-2). A real shop's
goods come on a document: a delivery (STK-3) or an opening count (STK-7). Neither is built, so a line here names the
shelf it lands on as its source; DATA-7 moves them onto those documents.

goods_arrivals works everything out from the dates alone, with no database: the seed posts what it says
(put_goods_on_the_shelves), and the seed's check that a morning's demo holds the goods counts the same list
(holds_its_goods).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from itertools import groupby
from zoneinfo import ZoneInfo

from apps.catalog.models import Product
from apps.core.links import link_type_of
from apps.core.tenancy import shop_context
from apps.demo.products import DEMO_PRODUCTS, DemoProduct
from apps.inventory.models import Batch, MovementType, StockMovement
from apps.inventory.services import StockLine, find_or_add_batch, post_movements
from apps.shops.models import Shop, Side, StockLocation


@dataclass(frozen=True)
class DemoLot:
    # One lot of a medicine: the number on its box, how many days after the demo is made it expires (below 0 for one
    # that has expired already), and how many of the product's first kipimo the shop holds.
    number: str
    ends_in_days: int
    count: int


@dataclass(frozen=True)
class DemoGoods:
    # What the shop holds of one product, by its name in DEMO_PRODUCTS, on the shelf of each side that sells it, in its
    # first kipimo: on the first day, and what each Monday brings. A product that tracks lots has `lots` instead.
    product: str
    first_day: int = 0
    each_week: int = 0
    lots: tuple[DemoLot, ...] = ()


# Every product with a kipimo; Molasses has none yet, so nothing to count it in.
DEMO_GOODS = (
    # Dawa.
    DemoGoods("Amitraz 12.5% 100 ml", 35, 14),
    DemoGoods("Cypermethrin pour-on 500 ml", 18, 5),
    DemoGoods("Levamisole vidonge", 32, 8),
    DemoGoods("Vitamini ya kuku 100 g", 50, 15),
    DemoGoods("Sindano 10 ml", 80, 26),
    DemoGoods("Pampu ya kunyunyizia 16 L", 10, 2),
    # No price yet, so nobody sells it and no more comes.
    DemoGoods("Sabuni ya mbwa", 12),
    # The medicines, by lot. The three the expiry list shows (STK-11): Albendazole's older lot, which expired a week ago
    # with bottles still on the shelf, the red line on top (it was good on the demo's first day, a month ago or more);
    # Ivermectin's older lot, within 30 days, beside a newer one, so SALE-8 has two to pick between; and the kideri
    # vaccine's, within 90.
    DemoGoods("Ivermectin 1% 50 ml", lots=(DemoLot("IVM-014", 25, 8), DemoLot("IVM-021", 400, 20))),
    DemoGoods("Albendazole 2.5% 1 L", lots=(DemoLot("ALB-002", -7, 3), DemoLot("ALB-007", 500, 10))),
    DemoGoods("Oxytetracycline 20% 100 ml", lots=(DemoLot("OXY-032", 450, 15),)),
    DemoGoods("Chanjo ya kideri, dozi 100", lots=(DemoLot("KDR-118", 80, 20),)),
    DemoGoods("Chanjo ya gumboro, dozi 100", lots=(DemoLot("GMB-052", 390, 12),)),
    # On both shelves, as many on each.
    DemoGoods("Chumvi ya madini", 36, 8),
    # Vyakula: bags, and the two sold by the kilo alone.
    DemoGoods("Pumba ya mahindi", 30, 12),
    DemoGoods("Layers mash", 12, 3),
    DemoGoods("Broiler starter", 8, 2),
    DemoGoods("Growers mash", 8, 2),
    DemoGoods("Dairy meal", 18, 2),
    DemoGoods("Mashudu ya alizeti", 10, 3),
    DemoGoods("Unga wa mifupa", 75, 18),
    DemoGoods("Dagaa wa kuku", 80, 22),
    DemoGoods("Chokaa ya mifugo", 8, 2),
)

# When goods reach a shelf, by the shop's clock: 06:30, before anyone is in (the first taps come from 07:10), so a day's
# goods are there for its first sale.
GOODS_COME_AT = time(6, 30)
MONDAY = 0


@dataclass(frozen=True)
class Arrival:
    # Goods reaching one side's shelf on one day: which product, how much in its base unit, and the lot, for a medicine.
    day: date
    type: MovementType
    side: str
    product: str
    quantity: Decimal
    lot: DemoLot | None = None


def goods_arrivals(first_day: date, today: date) -> list[Arrival]:
    """All the goods that reached the demo's shelves from its `first_day` to the day before `today`, oldest first: the
    first day's (opening), then each Monday's after it (receipt). None on `today` itself: the demo is made in its first
    hour, before any lorry. From the dates alone, so two mornings' lists for the same dates are the same."""
    sold = {item.name: item for item in DEMO_PRODUCTS}
    arrivals: list[Arrival] = []
    for goods in DEMO_GOODS:
        item = sold[goods.product]
        for side in item.sides:
            for lot in goods.lots:
                arrivals.append(
                    Arrival(first_day, MovementType.OPENING, side, item.name, _in_base_unit(item, lot.count), lot)
                )
            if goods.first_day:
                arrivals.append(
                    Arrival(first_day, MovementType.OPENING, side, item.name, _in_base_unit(item, goods.first_day))
                )
            if goods.each_week:
                week = _in_base_unit(item, goods.each_week)
                arrivals += [
                    Arrival(day, MovementType.RECEIPT, side, item.name, week) for day in _mondays(first_day, today)
                ]
    # By day, then side: one shelf's goods of one day together, as one lorry brings them (put_goods_on_the_shelves).
    # sorted() keeps DEMO_GOODS' order within them.
    return sorted(arrivals, key=lambda arrival: (arrival.day, arrival.side))


def _in_base_unit(item: DemoProduct, count: int) -> Decimal:
    # 30 bags of pumba are 1,500 kg: the first kipimo's size in the product's base unit, exact, a Decimal (rule 3).
    return count * Decimal(item.units[0].factor)


def _mondays(first_day: date, today: date) -> list[date]:
    # The Mondays after the first day and before today. Never the first day itself, whose goods are its opening.
    days = (first_day + timedelta(days=n) for n in range(1, (today - first_day).days))
    return [day for day in days if day.weekday() == MONDAY]


def put_goods_on_the_shelves(shop: Shop, sides: Mapping[str, Side], first_day: date, today: date) -> None:
    """Post goods_arrivals to the stock book of the demo `shop`, as the system, each on its side's one shelf (D2).
    Called inside the seed's block for the shop, after its products are made (stock_the_shop), which the stock's
    services join: every lot and total then gets its one line for the laptops at the block's end (STK-2), however many
    Mondays changed it."""
    zone = ZoneInfo(shop.timezone)
    # The seed's own products, by name. The seed runs on an emptied database, so there are no others.
    products = {product.name: product for product in Product.objects.all()}
    shelves = {code: StockLocation.objects.get(side=side, is_default=True) for code, side in sides.items()}
    for (day, type_, code), lorry in groupby(
        goods_arrivals(first_day, today), key=lambda arrival: (arrival.day, arrival.type, arrival.side)
    ):
        at = datetime.combine(day, GOODS_COME_AT, tzinfo=zone)
        shelf = shelves[code]
        post_movements(
            type=type_,
            lines=[
                StockLine(
                    location=shelf,
                    product=products[arrival.product],
                    quantity=arrival.quantity,
                    batch=None
                    if arrival.lot is None
                    else _the_lot(products[arrival.product], arrival.lot, today=today, received_at=at),
                )
                for arrival in lorry
            ],
            # No delivery or count to name yet (STK-3, STK-7), so the shelf itself. It takes its code from the list of
            # links, so the line's source can be loaded back, as every other's.
            source_type=link_type_of(shelf),
            source_id=shelf.pk,
            occurred_at=at,
            by=None,
        )


def _the_lot(product: Product, lot: DemoLot, *, today: date, received_at: datetime) -> Batch:
    # The medicine's lot, its end counted from the day the demo is made, so "within 30 days" stays true every morning.
    return find_or_add_batch(
        product,
        lot_number=lot.number,
        expiry_date=today + timedelta(days=lot.ends_in_days),
        received_at=received_at,
        by=None,
    )


def holds_its_goods(shop: Shop, first_day: date, today: date) -> bool:
    """Whether today's demo holds the goods this list puts on its shelves: as for its products, a deploy whose seed
    brings goods must not keep a demo an older seed made that morning without them, or its shelves would stay at 0 until
    the next morning. Counted by the stock book's own lines, which nothing changes or deletes (S1), so a visitor's sales
    never make a stocked shop look empty: only the lines the system wrote for goods coming in, which no visitor can."""
    with shop_context(shop):
        came = StockMovement.objects.filter(
            type__in=(MovementType.OPENING, MovementType.RECEIPT), created_by__isnull=True
        ).count()
    return came >= len(goods_arrivals(first_day, today))
