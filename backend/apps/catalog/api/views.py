"""apps/catalog/api/views.py — the catalog routes an office screen calls, under /api/v1/catalog/ (03 §5.10).

The products, as Bidhaa shows them (CAT-3): the list, with the server's search; and one product's own page (CAT-4).
And the shop's tags, which Bidhaa mpya's form ticks (CAT-4).

Thin, as every route is (ADR-0015): the products are found and read by the selectors (apps/catalog/selectors.py).
"""

from typing import Any, cast

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.api.pagination import ProductPage
from apps.catalog.api.serializers import ProductLineSerializer, ProductSerializer, ProductsQuery, TagSerializer
from apps.catalog.models import Product, Tag
from apps.catalog.selectors import (
    ProductInFull,
    in_tag_order,
    on_the_list,
    product_in_full,
    product_lines,
    products_found,
    products_sold_on,
)
from apps.core.api.base import SEES_THE_SIDE, ShopViewSet
from apps.shops.models import Shop
from apps.shops.selectors import shop_today


class ProductViewSet(ShopViewSet[Product]):
    # GET products/?q=…: Bidhaa's boxes, A to Z, 50 at a time (CAT-3). GET products/{id}/: one product's own page
    # (CAT-4).
    model = Product
    # A product has no one side: it is the whole shop's, sold on one side or more (ProductSide). So the base keeps none
    # of its rows by a side link, and base_rows below keeps them to the sides they are sold on instead (CAT-1's note).
    side_field = None
    # Seeing the products asks no key of its own: whoever works on a side sees what is sold there, as the counter shows
    # every seller the same names and prices (CAT-3); and a product's own page, kept to the same sides (CAT-4). A
    # suspended person holds no key, so sees no side, and none.
    action_permissions = {"list": SEES_THE_SIDE, "retrieve": SEES_THE_SIDE}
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
        found = products_found(on_the_list(self.get_queryset()), query.validated_data.get("q", ""))
        # cast: the page class named above; DRF types its paginator as any page's, and a page that may be no page.
        pages = cast(ProductPage, self.paginator)
        pages.close = found.close
        page = cast("list[Product]", self.paginate_queryset(found.products))
        today = shop_today(Shop.objects.get(pk=self.actor.shop_id))
        lines = product_lines(page, sides=self.visible_sides(request), today=today)
        return self.get_paginated_response(ProductLineSerializer(lines, many=True).data)

    @extend_schema(responses=ProductSerializer)
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Found among the products sold on a side the person sees (base_rows): any other, of this shop or another, is
        # "not found", as if it were not there (03 §5.4). An archived one too, as CAT-9's list opens its page.
        return Response(ProductSerializer(self.in_full(self.get_object())).data)

    def in_full(self, product: Product) -> ProductInFull:
        # The product as its page shows it, on the shop's today, with only the sides the person sees.
        today = shop_today(Shop.objects.get(pk=self.actor.shop_id))
        return product_in_full(product, sides=self.visible_sides(self.request), today=today)


class TagViewSet(ShopViewSet[Tag]):
    # GET tags/: the shop's Lebo, for Bidhaa mpya's form to tick (CAT-4). Adding one and changing one come with CAT-10.
    model = Tag
    # A tag is the whole shop's: one list of words serves both sides' searches (CAT-1). Whoever sees a side sees every
    # one; whoever sees none, as a person suspended, sees none (the base's get_queryset).
    side_field = None
    # Seeing them asks no key of its own, as seeing the products doesn't (CAT-3).
    action_permissions = {"list": SEES_THE_SIDE}
    serializer_class = TagSerializer
    # In one answer, never in pages: a shop holds dozens of words, and the form shows them all at once.
    pagination_class = None

    @extend_schema(responses=TagSerializer(many=True))
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(TagSerializer(in_tag_order(self.get_queryset()), many=True).data)
