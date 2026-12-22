"""apps/sales/selectors.py — what other code reads of the shop's sales. Today one read: a laptop's last receipt number,
which the bootstrap gives a laptop filled again after a wipe (SALE-4, ADR-0007).

    D1-0012   side D · laptop 1 · its 12th sale

The laptop makes the number itself, offline, from its own count (src/offline/outbox.ts); nothing on the server hands one
out, and two sales may share one (Jack, SALE-2: A). So the sales it kept are where the server learns the count.
"""

from django.db.models import BigIntegerField, Max
from django.db.models.functions import Cast, Substr

from apps.core.tenancy import ShopMismatch, current_shop
from apps.people.models import Device
from apps.sales.models import Sale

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
