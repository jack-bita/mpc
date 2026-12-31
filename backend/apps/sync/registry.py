"""apps/sync/registry.py — the registry: every table a shop's devices keep a copy of, with the rows a device gets and
the fields it may see (SYNC-2; 03 §6.1, §6.4).

A shared laptop works offline from its own copy of the shop's lists. This file is the one list of what that copy holds:

    code              rows (apps/sync/selectors.py)    fields (apps/sync/api/serializers.py)
    side              side_rows                        SideRecord
    payment_account   payment_account_rows             PaymentAccountRecord
    staff             staff_rows                       StaffRecord
    setting           setting_rows                     SettingRecord
    tag               tag_rows                         TagRecord
    product           product_rows                     ProductRecord
    product_side      product_side_rows                ProductSideRecord
    product_tag       product_tag_rows                 ProductTagRecord
    selling_unit      selling_unit_rows                SellingUnitRecord
    price             price_rows                       PriceRecord
    batch             batch_rows                       BatchRecord
    stock_balance     stock_balance_rows               StockBalanceRecord
    drawer_session    drawer_session_rows              DrawerSessionRecord

The bootstrap sends every entry at once (SYNC-2). The pull sends the records that changed (SYNC-3): a line of the
change log names its table by the same code (apps/core/links.py), so the pull finds the line's rows and fields here, and
a record no longer among an entry's rows has left the device's lists. A table missing here never reaches a device, and a
field missing from its serializer never leaves the server.

The order is the bootstrap's: sides first, as the other tables name them; the product list after the shop's own lists,
each of its tables after the ones it names (CAT-6); the stock after them, as it names products (STK-2); the open drawers
last, as they name accounts and people (CASH-1). A later card that sends a new table adds its entry here, with a code in
LINK_TYPES, and the services that change it record each change (SYNC-15). Until then the pull passes over that table's
lines, so a device already past them never pulls them: the release that adds the entry raises the app's number and the
server's minimum, which apps/sync/tests/test_app_number.py holds to the registry, and its database version leaves a note
to fill again, so each device gets the table by a fresh bootstrap at its next sync (SYNC-13), as CAT-6's product list
did.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.db.models import Model, QuerySet
from rest_framework import serializers

from apps.shops.models import Shop
from apps.sync.api.serializers import (
    BatchRecord,
    DrawerSessionRecord,
    PaymentAccountRecord,
    PriceRecord,
    ProductRecord,
    ProductSideRecord,
    ProductTagRecord,
    SellingUnitRecord,
    SettingRecord,
    SideRecord,
    StaffRecord,
    StockBalanceRecord,
    TagRecord,
)
from apps.sync.selectors import (
    batch_rows,
    drawer_session_rows,
    payment_account_rows,
    price_rows,
    product_rows,
    product_side_rows,
    product_tag_rows,
    selling_unit_rows,
    setting_rows,
    side_rows,
    staff_rows,
    stock_balance_rows,
    tag_rows,
)


@dataclass(frozen=True)
class Syncable[M: Model]:
    # One table devices keep a copy of. Generic in its model, so mypy checks that the rows and the fields name the same
    # table.
    # The table's link type code, as a line of the change log names it ("side").
    code: str
    # The rows a device of the shop holds. The shop must be the one open (T1).
    rows: Callable[[Shop], QuerySet[M]]
    # The fields a device may see of each row, and nothing more.
    serializer: type[serializers.ModelSerializer[M]]


# Code → entry. Any: the entries name different tables, so the dict can't name one.
REGISTRY: dict[str, Syncable[Any]] = {
    entry.code: entry
    for entry in (
        Syncable("side", side_rows, SideRecord),
        Syncable("payment_account", payment_account_rows, PaymentAccountRecord),
        Syncable("staff", staff_rows, StaffRecord),
        Syncable("setting", setting_rows, SettingRecord),
        # The product list (CAT-6), which the counter sells from offline. App number 3 and database version 5 bring it.
        Syncable("tag", tag_rows, TagRecord),
        Syncable("product", product_rows, ProductRecord),
        Syncable("product_side", product_side_rows, ProductSideRecord),
        Syncable("product_tag", product_tag_rows, ProductTagRecord),
        Syncable("selling_unit", selling_unit_rows, SellingUnitRecord),
        Syncable("price", price_rows, PriceRecord),
        # The stock (STK-2): the drugs' batches, then the totals, which name them. App number 4 and database version 6
        # bring it.
        Syncable("batch", batch_rows, BatchRecord),
        Syncable("stock_balance", stock_balance_rows, StockBalanceRecord),
        # The drawers' days that are open (CASH-1). App number 5 and database version 8 bring it.
        Syncable("drawer_session", drawer_session_rows, DrawerSessionRecord),
    )
}
