"""apps/sales/selectors.py — what other code reads of the shop's sales.

What the shop sold in a period (sales_totals), for *Mauzo*, the office page (SALE-17): the whole, each side's, and a row
per day or per month that had sales.

    23 Dec 2026   5 sales   281,500      Dawa 3 sales, 66,500 · Vyakula 2 sales, 215,000

One day's sales (days_sales), newest first, for the same page's list, which always adds up to the day's total. And one
sale whole (whole_sale), with its lines and how it was paid, for its own page.

And a laptop's last receipt number (last_receipt_number), which the bootstrap gives a laptop filled again after a wipe
(SALE-4, ADR-0007).

    D1-0012   side D · laptop 1 · its 12th sale

The laptop makes the number itself, offline, from its own count (src/offline/outbox.ts); nothing on the server hands one
out, and two sales may share one (Jack, SALE-2: A). So the sales it kept are where the server learns the count.
"""

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import (
    BigIntegerField,
    Count,
    F,
    Max,
    Prefetch,
    QuerySet,
    Sum,
    TextChoices,
    prefetch_related_objects,
)
from django.db.models.functions import Cast, Substr, TruncMonth

from apps.core.tenancy import ShopMismatch, current_shop
from apps.people.models import Device
from apps.sales.models import PaymentAllocation, Sale, SaleLine, SaleStatus
from apps.shops.models import Side

# The most digits read as a laptop's count: 999,999,999 sales, past any laptop's life. A longer one is an odd number the
# server kept as sent; taken as the count, it would make every later receipt that long.
_MOST_DIGITS = 9


def last_receipt_number(device: Device) -> int:
    """The highest count on the receipts of `device`, whose shop must be the one open: 12 for D1-0012; 0 when the shop
    holds none of its sales.

    By the laptop's code in the number, never by the laptop that sent the sale: a rescue file carries a dying laptop's
    sales to another one (SYNC-12), and their numbers are still used up. A code is never given twice in a shop (D7), so
    the code alone says whose the number is, whatever side's letter stands before it. Sales the laptop never sent
    aren't here, nor those the server refused, which left no sale: after a wipe their numbers may come again, which
    SALE-2 allows.

    Reads the shop's sales, no index of its own: asked once for a laptop filled, not at each sync."""
    # T1: another shop's laptop 1 has the same code. The scoped manager would read the open shop's sales for it and
    # answer with this shop's count, so it is refused.
    if device.shop_id != current_shop():
        raise ShopMismatch("last_receipt_number was asked for a laptop of another shop.")
    start = len(f"D{device.code}-") + 1  # Substr counts letters from 1
    # The whole number matched, so laptop 1 never takes D12-0040, and an odd number (a word, no digits) is passed over
    # rather than stopping the laptop from being filled. Read as an integer: as text, "10000" sorts before "9999".
    highest = Sale.objects.filter(number__regex=rf"^[A-Z]{device.code}-[0-9]{{1,{_MOST_DIGITS}}}$").aggregate(
        highest=Max(Cast(Substr("number", start), BigIntegerField()))
    )["highest"]
    return highest or 0


def _that_count(sales: QuerySet[Sale]) -> QuerySet[Sale]:
    # Only a completed sale counts: its money came in and its goods went out. One cancelled (SALE-11) or still waiting
    # for its cashier (R2) is no money the shop took. One rule, for the totals and for the list under them, so a day's
    # list always adds up to its total.
    return sales.filter(status=SaleStatus.COMPLETED)


class RowsBy(TextChoices):
    # What one row of a period stands for: a day, for a month or a range of dates; a month, for a year.
    DAY = "day", "A row per day"
    MONTH = "month", "A row per month"


@dataclass
class Sold:
    """How many sales, and what they came to. Added to as the period's groups are read."""

    count: int = 0
    total: Decimal = Decimal(0)

    def add(self, count: int, total: Decimal) -> None:
        self.count += count
        self.total += total


@dataclass(frozen=True)
class SideSold:
    side: Side
    sold: Sold


@dataclass(frozen=True)
class RowSold:
    # The day, or the month's first day.
    date: dt.date
    sold: Sold


@dataclass(frozen=True)
class SalesTotals:
    whole: Sold
    # In the order of their letters, as every list of sides is.
    sides: list[SideSold]
    # Newest first, and only the days or months that had a sale.
    rows: list[RowSold]


def sales_totals(
    sales: QuerySet[Sale], *, seen: Collection[uuid.UUID] | None, first: dt.date, last: dt.date, by: RowsBy
) -> SalesTotals:
    """What `sales` came to from `first` to `last`, both counted, by the day each was made in the shop (02 §1): a sale
    made offline and sent a day late counts on its own day. `sales`: the ones the person asking may see. `seen`: the
    sides they may see, or None for all. The two must say the same, and the route hands both from one rule (PPL-5): a
    sum gives a hidden side away as surely as a row does. Only the sales that count (_that_count)."""
    starts = TruncMonth("business_date") if by == RowsBy.MONTH else F("business_date")
    # One question, answered with a line per day (or month) and side, which the database adds up: a year of a busy
    # shop is tens of thousands of sales, and a few hundred lines. And only one, as a sale may arrive between two: the
    # whole, the sides and the rows all come from the same lines, so they always agree.
    groups = (
        _that_count(sales)
        .filter(business_date__range=(first, last))
        .order_by()  # an order of the table's own would join the groups, and split them
        .values("side_id", starts=starts)
        .annotate(count=Count("pk"), money=Sum("total"))
    )
    whole = Sold()
    by_side: defaultdict[uuid.UUID, Sold] = defaultdict(Sold)
    by_start: defaultdict[dt.date, Sold] = defaultdict(Sold)
    for group in groups:
        for part in (whole, by_side[group["side_id"]], by_start[group["starts"]]):
            part.add(group["count"], group["money"])
    sides = Side.objects.order_by("code")
    if seen is not None:
        sides = sides.filter(pk__in=seen)
    return SalesTotals(
        whole=whole,
        # A side in use shows even at 0, as nothing sold is an answer too. One switched off (ADR-0033) shows only where
        # it sold, or the sides wouldn't add up to the whole.
        sides=[SideSold(side, by_side[side.pk]) for side in sides if side.is_live or side.pk in by_side],
        rows=[RowSold(date, by_start[date]) for date in sorted(by_start, reverse=True)],
    )


def _with_its_lines() -> Prefetch[str]:
    # A sale's lines, each with its product and its unit, in the order the seller put them in: by when each was saved,
    # as post_sale saves them one after another in that order. Their ids wouldn't do: the laptop makes a sale's
    # together, and two of one millisecond stand in no set order (src/lib/ids.ts).
    return Prefetch(
        "lines", queryset=SaleLine.objects.select_related("product", "selling_unit").order_by("created_at", "id")
    )


def days_sales(sales: QuerySet[Sale], day: dt.date) -> QuerySet[Sale]:
    """The ones of `sales` made on `day`, the shop's own (02 §1), that count (_that_count), each with its side, its
    seller and its lines: what a row of *Mauzo*'s list says. In no order yet: the list's pages put them newest first
    (SalesPage). `sales`: the ones the person asking may see.

    Loaded with the sales, in a question or two for a whole page, never one per sale."""
    return (
        _that_count(sales)
        .filter(business_date=day)
        .select_related("side", "created_by")
        .prefetch_related(_with_its_lines())
    )


def whole_sale(sale: Sale) -> Sale:
    """`sale`, found already among those the person asking may see, with its side, its seller, its lines and the money
    that paid it loaded onto it, for its own page.

    How it was paid is read from the allocations, never the sale's stored `paid` alone: each says how much of which
    payment paid this sale (02 §10), so a sale paid part in cash and part by M-Pesa shows both (MONEY-4)."""
    money = PaymentAllocation.objects.select_related("payment").order_by("created_at", "id")
    prefetch_related_objects([sale], "side", "created_by", _with_its_lines(), Prefetch("allocations", queryset=money))
    return sale
