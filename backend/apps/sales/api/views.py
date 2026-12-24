"""apps/sales/api/views.py — the sales routes the office calls, under /api/v1/sales/ (SALE-17, 03 §5.10).

    GET totals/?first=2026-12-01&last=2026-12-31            what the shop sold in a period, with a row per day
    GET totals/?first=2026-01-01&last=2026-12-31&by=month   the same, with a row per month
    GET sales/?day=2026-12-23                               a day's sales, newest first, in pages
    GET sales/{id}/                                         one sale, whole

For *Mauzo*, where the owner and the managers read what the shop sold. Only reads: a sale is made at a counter, offline
too, and arrives by the push (SALE-15). Thin, as every route is (ADR-0015): the sums are the selectors'.
"""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.api.base import ShopViewSet
from apps.core.permissions import Permission
from apps.sales.api.pagination import SalesPage
from apps.sales.api.serializers import (
    DaySalesQuery,
    SaleRowSerializer,
    SaleSerializer,
    SaleTotalsAnswer,
    SaleTotalsQuery,
)
from apps.sales.models import Sale
from apps.sales.selectors import RowsBy, days_sales, sales_totals, whole_sale
from apps.shops.models import Shop
from apps.shops.selectors import shop_today


class SaleTotalsViewSet(ShopViewSet[Sale]):
    # GET totals/: a period's sums, one answer and never a sale itself.
    model = Sale
    side_field = "side"
    # What a side took is for whoever reads the reports (02 §5): the owner and the managers, and not the seller who made
    # the sales. The base keeps the sales summed to the sides where the key is held (CTRL-4), and refuses someone who
    # holds it nowhere.
    action_permissions = {"list": Permission.REPORT_VIEW}
    # One answer, not pages: at most a row per day of a year.
    pagination_class = None

    @extend_schema(parameters=[SaleTotalsQuery], responses=SaleTotalsAnswer)
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        asked = SaleTotalsQuery(data=request.query_params)
        asked.is_valid(raise_exception=True)
        first, last = asked.validated_data["first"], asked.validated_data["last"]
        totals = sales_totals(
            # The sales and the sides' names by the base's one rule, so neither shows what the other hides.
            self.get_queryset(),
            seen=self.visible_sides(request),
            first=first,
            last=last,
            by=RowsBy(asked.validated_data["by"]),
        )
        # The visit's own shop, open already (ShopViewSet); its row isn't a guarded table.
        today = shop_today(Shop.objects.get(pk=self.actor.shop_id))
        return Response(SaleTotalsAnswer({"first": first, "last": last, "today": today, "totals": totals}).data)


class SaleViewSet(ShopViewSet[Sale]):
    # GET sales/?day=…: the sales of one day, under *Mauzo*'s total of it; GET sales/{id}/: one of them, on its page.
    model = Sale
    side_field = "side"
    # Behind the same key as the totals, on the same sides: whoever may read the sum may read what it is made of.
    action_permissions = {"list": Permission.REPORT_VIEW, "retrieve": Permission.REPORT_VIEW}
    serializer_class = SaleRowSerializer
    pagination_class = SalesPage

    @extend_schema(parameters=[DaySalesQuery], responses=SaleRowSerializer(many=True))
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        asked = DaySalesQuery(data=request.query_params)
        asked.is_valid(raise_exception=True)
        page = self.paginate_queryset(days_sales(self.get_queryset(), asked.validated_data["day"]))
        return self.get_paginated_response(SaleRowSerializer(page, many=True).data)

    @extend_schema(responses=SaleSerializer)
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # One of a side whose reports the person may not read, another shop's, or an id no shop has: "not found", alike
        # (get_object).
        return Response(SaleSerializer(whole_sale(self.get_object())).data)
