"""apps/sales/tests/helpers.py — the sale tests' shared rows: pumba by the bag and by the kilo, and a side's cash
drawer, for the tests of post_sale (SALE-2) and of the sale a laptop pushes (SALE-15, in apps/sync/tests, as `sync` may
import `sales` but not the other way round). Tests only. Fake data only: the repo is public (03 §10).
"""

import uuid
from decimal import Decimal

from apps.catalog.models import SellingUnit
from apps.catalog.services import NewUnit, StartingSide, add_product_with_units
from apps.core.tenancy import shop_context
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, Side


def pumba_units(
    side: Side, name: str = "Pumba ya mahindi", *, tracks_batches: bool = False
) -> tuple[SellingUnit, SellingUnit]:
    # Pumba by the bag (50 kg, 65,000, floor 60,000) and by the kilo (1 kg, 1,400, weighed, no floor), as E2 lists it.
    with shop_context(side.shop_id):
        product = add_product_with_units(
            side.shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side)],
            units=[
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Mfuko 50 kg",
                    word_one="mfuko",
                    word_many="mifuko",
                    factor=Decimal("50"),
                    retail=Decimal("65000"),
                    floor=Decimal("60000"),
                ),
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Kilo",
                    word_one="kilo",
                    word_many="kilo",
                    factor=Decimal("1"),
                    retail=Decimal("1400"),
                    is_weighed=True,
                ),
            ],
            by=None,
            tracks_batches=tracks_batches,
        )
        units = {unit.name: unit for unit in SellingUnit.objects.filter(product=product)}
        return units["Mfuko 50 kg"], units["Kilo"]


def drawer_of(side: Side) -> PaymentAccount:
    # The side's own cash drawer, which add_side made with it (SHOP-2).
    with shop_context(side.shop_id):
        return PaymentAccountSide.objects.get(side=side, account__kind=PaymentAccountKind.CASH_DRAWER).account
