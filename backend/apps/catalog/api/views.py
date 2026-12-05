"""apps/catalog/api/views.py — the catalog routes an office screen calls, under /api/v1/catalog/ (03 §5.10).

The products, as Bidhaa shows them (CAT-3): the list, with the server's search. A product's page, its create and its
edit come with CAT-4.

Thin, as every route is (ADR-0015): the products are found and read by the selectors (apps/catalog/selectors.py).
"""

from typing import Any, cast

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.api.pagination import ProductPage
from apps.catalog.api.serializers import ProductLineSerializer, ProductsQuery
from apps.catalog.models import Product, ProductStatus
from apps.catalog.selectors import product_lines, products_found, products_sold_on
from apps.core.api.base import SEES_THE_SIDE, ShopViewSet
from apps.shops.models import Shop
from apps.shops.selectors import shop_today


class ProductViewSet(ShopViewSet[Product]):
    # GET products/?q=…: Bidhaa's boxes, A to Z, 50 at a time (CAT-3).
    model = Product
    # A product has no one side: it is the whole shop's, sold on one side or more (ProductSide). So the base keeps none
    # of its rows by a side link, and base_rows below keeps them to the sides they are sold on instead (CAT-1's note).
    side_field = None
    # Seeing the products asks no key of its own: whoever works on a side sees what is sold there, as the counter shows
    # every seller the same names and prices (CAT-3). A suspended person holds no key, so sees no side, and none.
    action_permissions = {"list": SEES_THE_SIDE}
    serializer_class = ProductLineSerializer
    pagination_class = ProductPage

    def base_rows(self) -> QuerySet[Product]:
        # Only the products sold on a side the person sees: a Vyakula seller never sees a Dawa-only product. Here, not
        # in list(), so every read of the route keeps to it, CAT-4's page of one product too (get_queryset builds on
        # this). The base then shows them only to whoever sees a side at all.
        return products_sold_on(super().base_rows(), self.visible_sides(self.request))

    @extend_schema(parameters=[ProductsQuery], responses=ProductLineSerializer(many=True))
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        query = ProductsQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        # The active products: an archived one leaves the list (CAT-4 shows them, with bring-back).
        active = self.get_queryset().filter(status=ProductStatus.ACTIVE)
        found = products_found(active, query.validated_data.get("q", ""))
        # cast: the page class named above; DRF types its paginator as any page's, and a page that may be no page.
        pages = cast(ProductPage, self.paginator)
        pages.close = found.close
        page = cast("list[Product]", self.paginate_queryset(found.products))
        today = shop_today(Shop.objects.get(pk=self.actor.shop_id))
        lines = product_lines(page, sides=self.visible_sides(request), today=today)
        return self.get_paginated_response(ProductLineSerializer(lines, many=True).data)
