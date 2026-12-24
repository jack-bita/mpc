"""apps/inventory/api/urls.py — the stock routes, mounted under /api/v1/inventory/ by config/urls.py (STK-10)."""

from rest_framework.routers import SimpleRouter

from apps.inventory.api.views import StockViewSet

# SimpleRouter, as every app's: `basename` names the routes, as ShopViewSet has no `queryset` to read it from.
router = SimpleRouter()
router.register("stock", StockViewSet, basename="stock")

urlpatterns = router.urls
