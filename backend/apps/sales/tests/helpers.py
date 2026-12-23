"""apps/sales/tests/helpers.py — the sale tests' shared rows: pumba by the bag and by the kilo, a side's cash drawer,
and a bag sold under a receipt number, for the tests of post_sale (SALE-2), of the sale a laptop pushes (SALE-15), of a
laptop's last receipt (SALE-4) and of Mauzo's totals (SALE-17). The push's and the receipts' are in apps/sync/tests too,
as `sync` may import `sales` but not the other way round. Tests only. Fake data only: the repo is public (03 §10).
"""

import datetime as dt
import uuid
from decimal import Decimal

from apps.catalog.models import SellingUnit
from apps.catalog.services import NewUnit, StartingSide, add_product_with_units
from apps.core.tenancy import shop_context
from apps.people.models import Device, StaffMember
from apps.sales.models import Sale
from apps.sales.services import CashTaken, FromTheCounter, NewLine, post_sale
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


# When a bag is sold, unless a test says otherwise: 22 December 2026, 10:14 in Arusha (UTC+3).
TUESDAY_1014 = dt.datetime(2026, 12, 22, 7, 14, tzinfo=dt.UTC)


def sold_bag(
    side: Side,
    device: Device,
    by: StaffMember,
    *,
    number: str,
    seq: int = 1,
    bag: SellingUnit | None = None,
    price: str = "65000",
    at: dt.datetime = TUESDAY_1014,
    received_at: dt.datetime | None = None,
) -> Sale:
    # A bag of pumba sold on `side` for `price` in cash, its receipt `number`, sent by `device` as its record `seq`.
    # `bag`: the bag of a pumba already on the side, for a second sale; None adds one. `at`: when it was sold, by the
    # laptop's clock; `received_at`: when it reached the server, at once unless a test says later.
    unit = bag or pumba_units(side)[0]
    paid = Decimal(price)
    with shop_context(side.shop_id):
        return post_sale(
            sale_id=uuid.uuid7(),
            side=side,
            number=number,
            counter=FromTheCounter(device=device, device_seq=seq, client_time=at, received_at=received_at or at),
            lines=[
                NewLine(
                    line_id=uuid.uuid7(),
                    product=unit.product,
                    selling_unit=unit,
                    quantity=Decimal("1"),
                    list_price=paid,
                    floor_price=None,
                    unit_price=paid,
                    line_total=paid,
                )
            ],
            step=Decimal("1"),
            cash=CashTaken(payment_id=uuid.uuid7(), account=drawer_of(side), amount=paid),
            occurred_at=at,
            by=by,
        )
