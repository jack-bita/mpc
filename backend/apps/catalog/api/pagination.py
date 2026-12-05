"""apps/catalog/api/pagination.py — how the list of products comes in pages (CAT-3): 50 at a time, as every long list,
but A to Z by name, not newest first, and saying whether the search only came close (products_found).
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
        return answer

    def get_paginated_response_schema(self, schema: dict[str, Any]) -> dict[str, Any]:
        # The same in the API's description, so the app's types know it (ADR-0025).
        page = super().get_paginated_response_schema(schema)
        page["properties"]["close"] = {
            "type": "boolean",
            "description": "True when nothing held the typed text, and these products only come close to it.",
        }
        page["required"] = [*page["required"], "close"]
        return page
