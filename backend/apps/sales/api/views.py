"""apps/sales/api/views.py — the sales routes the office calls, under /api/v1/sales/ (SALE-17, 03 §5.10).

    GET totals/?first=2026-12-01&last=2026-12-31            what the shop sold in a period, with a row per day
    GET totals/?first=2026-01-01&last=2026-12-31&by=month   the same, with a row per month

For *Mauzo*, where the owner and the managers read what the shop sold. Only reads: a sale is made at a counter, offline
too, and arrives by the push (SALE-15). Thin, as every route is (ADR-0015): the sums are the selectors'.
"""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.api.base import ShopViewSet
from apps.core.permissions import Permission
from apps.sales.api.serializers import SaleTotalsAnswer, SaleTotalsQuery
from apps.sales.models import Sale
from apps.sales.selectors import RowsBy, sales_totals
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
