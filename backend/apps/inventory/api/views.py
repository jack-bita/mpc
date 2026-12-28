"""apps/inventory/api/views.py — the stock routes the office calls, under /api/v1/inventory/ (STK-10, STK-11; 03 §5.10).

    GET stock/?side=<id>                                   what is left of each product on a side, A to Z, 20 a page
    GET stock/?side=<id>&q=kupe&order=za&size=50&page=2    the ones a search finds, Z to A, 50 a page
    GET stock/<id>/                                        one product: what each side holds, and its lots
    GET stock/expiring/                                    the lots that expire soon, on every side the person sees

For *Mzigo*. Only reads: stock moves by a document, a sale (SALE-2) or a delivery (STK-3), never by an office route of
its own. Thin, as every route is (ADR-0015): the reads are the selectors'.
"""

import datetime as dt
import uuid
from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.models import Product
from apps.core.api.base import SEES_THE_SIDE, ShopViewSet
from apps.inventory.api.serializers import ExpiringAnswer, ProductStockSerializer, StockAnswer, StockQuery
from apps.inventory.selectors import NameOrder, expiring_lots, product_stock, products_on_shelves, side_stock
from apps.shops.models import Shop
from apps.shops.selectors import shop_today


class StockViewSet(ShopViewSet[Product]):
    # GET stock/?side=…: one side's shelf, a line per product; GET stock/<id>/: one product, with its lots. The rows are
    # the products, each with its stock beside it: a product that never came has no total to list, and "nothing left" is
    # what Baba looks for.
    model = Product
    # A product belongs to the whole shop and is sold on one side or more, so, as on Bidhaa (CAT-3), the base keeps no
    # row by a side link, and base_rows below keeps them to the sides whose shelves they stand on.
    side_field = None
    # Whoever works on a side sees what is left there, a seller too (Jack, STK-10: A): *Uza* tells them the same, one
    # product at a time. What expires soon is the same goods, by their dates. A person suspended sees no side, so none
    # of this.
    action_permissions = {"list": SEES_THE_SIDE, "retrieve": SEES_THE_SIDE, "expiring": SEES_THE_SIDE}
    # Pages by number, not by a cursor as other long lists: "1–10 kati ya 13" needs the count and the place, which a
    # cursor doesn't know (03 §5.10). A product added between two taps may show twice or be passed over, for a list
    # read at a glance; a cursor guards a list that grows at its top all day, as sales do.
    pagination_class = None

    def base_rows(self) -> QuerySet[Product]:
        return products_on_shelves(super().base_rows(), self.visible_sides(self.request))

    @extend_schema(parameters=[StockQuery], responses=StockAnswer)
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        query = StockQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        asked = query.validated_data
        stock = side_stock(
            self._products_of(asked["side"]),
            side=asked["side"],
            typed=asked["q"],
            order=NameOrder(asked["order"]),
            size=asked["size"],
            page=asked["page"],
        )
        return Response(StockAnswer({"today": self._today(), "size": asked["size"], "stock": stock}).data)

    @extend_schema(responses=ProductStockSerializer)
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Found among the products with a shelf on a side the person sees (base_rows); any other, of this shop or
        # another, is "not found", as if it were not there (03 §5.4).
        stock = product_stock(self.get_object(), sides=self.visible_sides(request))
        return Response(ProductStockSerializer({"today": self._today(), "stock": stock}).data)

    # One list for all the person's sides, not a side at a time as Mzigo's (Jack, STK-11): what must leave a shelf today
    # is read first, whichever shelf it is. Its rows are totals, not this route's products, so the selector is told the
    # sides, the same ones get_queryset() keeps to.
    @extend_schema(responses=ExpiringAnswer)
    @action(detail=False, methods=["get"])
    def expiring(self, request: Request) -> Response:
        shop = self._shop()
        today = shop_today(shop)
        soon = expiring_lots(shop, sides=self.visible_sides(request), today=today)
        return Response(ExpiringAnswer({"today": today, "soon": soon}).data)

    def _shop(self) -> Shop:
        # The visit's own shop, open already (ShopViewSet); its row isn't a guarded table.
        return Shop.objects.get(pk=self.actor.shop_id)

    def _today(self) -> dt.date:
        return shop_today(self._shop())

    def _products_of(self, side: uuid.UUID) -> QuerySet[Product]:
        # The products to list for `side`: none when the person doesn't see it. Asked by hand, as the rows alone don't
        # say it: a salt sold on both sides is among Asha's rows, and its number on Foods would be told to her. An empty
        # list, not a refusal, as every list answers about what is hidden: the same as for another shop's side, or for
        # an id no side has, so it never tells that the side is there (03 §5.4).
        seen = self.visible_sides(self.request)
        rows = self.get_queryset()
        return rows if seen is None or side in seen else rows.none()
