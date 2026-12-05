"""apps/catalog/api/urls.py — the catalog routes, mounted under /api/v1/catalog/ by config/urls.py (CAT-3)."""

from rest_framework.routers import SimpleRouter

from apps.catalog.api.views import ProductViewSet

# SimpleRouter, as every app's: `basename` names the routes, as ShopViewSet has no `queryset` to read it from. Only the
# list today, so its one address is products/ ("product-list").
router = SimpleRouter()
router.register("products", ProductViewSet, basename="product")

urlpatterns = router.urls
