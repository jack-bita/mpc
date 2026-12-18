"""apps/catalog/api/pagination.py — how the list of products comes in pages (CAT-3): 50 at a time, as every long list,
but A to Z by name, not newest first, and saying whether the search only came close (products_found). The stopped
products, newest stop first (CAT-9); and a product's prices and buying prices, newest day first (CAT-5).
"""

from collections.abc import Sequence
from typing import Any

from django.db.models import QuerySet
from django.db.models.functions import Collate, Lower
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.pagination import CursorPage


class ProductPage(CursorPage):
    # A to Z by the name in small letters, so "amitraz" sits beside "Amoxicillin", never after every capital. In the
    # "C" collation, the order of the letters' codes: the same on every computer, as the database's own may differ
    # (the laptop's PostgreSQL and the demo's sort capitals apart differently), and a cursor must mean the same place
    # everywhere. A letter with an accent sorts after z there ("Éclair" after "Zinc"), rare in a shop's Swahili and
    # English names. A cursor marks its place by the first field alone, and DRF passes rows with the same one by
    # counting them, not by the id: the name in small letters is unique among a shop's active products (Product's name
    # rule), so no two share a place; the id only keeps one order for them inside a page. A list of archived products
    # (CAT-4), whose names can repeat, would page past them by that count.
    ordering = ("sort_name", "id")
    # True when nothing held the typed text and the products only come close (products_found): the page says so. The
    # view sets it before it answers a page.
    close = False
    # How many stopped products the person sees, for Bidhaa's link "Zisizouzwa tena (2)" (CAT-9). The view sets it on
    # the first page only; a later page says 0.
    stopped = 0

    def paginate_queryset(
        self, queryset: QuerySet[Any, Any] | Sequence[Any], request: Request, view: APIView | None = None
    ) -> list[Any] | None:
        # The name in small letters is worked out by PostgreSQL, as `sort_name`, for the order and for the cursor's
        # "after this name": here, where the order is named, so no view can page by it and forget it. A list handed
        # in instead of a query (DRF allows one) has no name to work out: products always come as a query.
        if isinstance(queryset, QuerySet):
            queryset = queryset.annotate(sort_name=Collate(Lower("name"), "C"))
        return super().paginate_queryset(queryset, request, view)

    def get_paginated_response(self, data: Any) -> Response:
        answer = super().get_paginated_response(data)
        answer.data["close"] = self.close
        answer.data["stopped"] = self.stopped
        return answer

    def get_paginated_response_schema(self, schema: dict[str, Any]) -> dict[str, Any]:
        # The same in the API's description, so the app's types know it (ADR-0025).
        page = super().get_paginated_response_schema(schema)
        page["properties"]["close"] = {
            "type": "boolean",
            "description": "True when nothing held the typed text, and these products only come close to it.",
        }
        page["properties"]["stopped"] = {
            "type": "integer",
            "description": (
                "How many stopped products the person sees, for the link to Zisizouzwa tena; on the first page only,"
                " 0 on a later one."
            ),
        }
        page["required"] = [*page["required"], "close", "stopped"]
        return page


class StoppedPage(CursorPage):
    # Zisizouzwa tena (CAT-9): newest stop first, by when it was last changed, which for a stopped product is its stop,
    # as a stopped product is never changed (product.archived) until it is brought back. Never by the name: stopped
    # names can repeat (Pumba stopped, a new Pumba added, stopped too), and a cursor marks its place by its first
    # field alone (ProductPage's note). The server's clock, as for every newest-first list (CursorPage); `-id` keeps
    # two stops of the same microsecond in one order. `updated_at` is never empty here: a stop is an edit.
    ordering = ("-updated_at", "-id")


class HistoryPage(CursorPage):
    # Historia ya bei (CAT-5): newest day first, and on one day the row written last first, as it is the one that
    # counts (LATEST_FIRST, apps/catalog/selectors.py): a raise for Monday above today's price, a same-day fix above
    # what it fixed. A day is no unique place, so the cursor passes rows of the same day by counting them, as DRF does;
    # `-created_at` and `-id` keep one order inside a day. The server's clock, as every newest-first list (CursorPage).
    # The trade-off (CAT-5's review): a price saved, between two taps of Onyesha zaidi, for the very day the last page
    # ended on, comes first among that day's rows and moves the count by one, so the next page repeats one row, and
    # the new one shows only when the page opens again. None is ever skipped, as no row is ever taken away (rule 2).
    # Kept so: a history is read now and then, a price change is rare, and opening the page again shows it whole.
    ordering = ("-effective_from", "-created_at", "-id")
