"""apps/catalog/api/urls.py — the catalog routes, mounted under /api/v1/catalog/ by config/urls.py (CAT-3, CAT-4)."""

from rest_framework.routers import SimpleRouter

from apps.catalog.api.views import ProductSideViewSet, ProductViewSet, SellingUnitViewSet, TagViewSet

# SimpleRouter, as every app's: `basename` names the routes, as ShopViewSet has no `queryset` to read it from. The
# products' list (products/, "product-list"); the shop's tags (tags/, "tag-list"), for Bidhaa mpya's form (CAT-4); a
# product's kipimo (units/, "unit-list") and its row on each side (product-sides/, "product-side-list", CAT-11).
router = SimpleRouter()
router.register("products", ProductViewSet, basename="product")
router.register("tags", TagViewSet, basename="tag")
router.register("units", SellingUnitViewSet, basename="unit")
router.register("product-sides", ProductSideViewSet, basename="product-side")

urlpatterns = router.urls
