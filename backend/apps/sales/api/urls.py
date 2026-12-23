"""apps/sales/api/urls.py — the sales routes, mounted under /api/v1/sales/ by config/urls.py (SALE-17)."""

from rest_framework.routers import SimpleRouter

from apps.sales.api.views import SaleTotalsViewSet, SaleViewSet

# SimpleRouter, as every app's: `basename` names the routes, as ShopViewSet has no `queryset` to read it from. Only
# reads: a sale is made at a counter and arrives by the push (SALE-15), never through an office route.
router = SimpleRouter()
router.register("totals", SaleTotalsViewSet, basename="sale-totals")
router.register("sales", SaleViewSet, basename="sale")

urlpatterns = router.urls
