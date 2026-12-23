"""apps/sales/api/pagination.py — how a day's sales come in pages (SALE-17): 50 at a time, as every long list, newest
made first.
"""

from apps.core.api.pagination import CursorPage


class SalesPage(CursorPage):
    # By when the sale was made in the shop, not when it reached the server, as other lists go: a morning's sales sent
    # at noon stand in the morning, where Baba looks for them. The order of the index the day is found by
    # (sales_sale_by_day), so a page reads its own fifty and no more. The id settles two made in the same instant.
    ordering = ("-occurred_at", "-id")
