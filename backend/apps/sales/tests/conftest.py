"""apps/sales/tests/conftest.py — the shop whose sales *Mauzo*'s tests read (SALE-17): its two sides in use, Dawa and
Vyakula; Baba, its owner; and a laptop that sells. Fake data only: the repo is public (03 §10).
"""

import datetime as dt
from collections.abc import Callable
from typing import Any

import pytest

from apps.catalog.models import SellingUnit
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import Device, StaffMember
from apps.sales.models import Sale
from apps.sales.tests.helpers import live, pumba_units, sold_bag
from apps.shops.models import Shop, Side
from apps.shops.services import add_side


@pytest.fixture
def dawa(side_a: Side) -> Side:
    return live(side_a)


@pytest.fixture
def vyakula(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return live(add_side(shop=shop_a, code="F", name="Vyakula", by=None))


@pytest.fixture
def baba(staff_a2: StaffMember, give_role: Callable[[StaffMember, RoleTemplate, Side | None], None]) -> StaffMember:
    give_role(staff_a2, RoleTemplate.OWNER, None)
    return staff_a2


@pytest.fixture
def sell(device_a: Device, staff_a: StaffMember) -> Callable[..., Sale]:
    # Sells a bag on a side, each sale the laptop's next: `sell(dawa, "10000", in_arusha(19))`.
    bags: dict[Any, SellingUnit] = {}
    count = 0

    def sell_a_bag(side: Side, price: str, at: dt.datetime, *, received_at: dt.datetime | None = None) -> Sale:
        nonlocal count
        count += 1
        if side.pk not in bags:
            bags[side.pk] = pumba_units(side, f"Pumba {side.name}")[0]
        number = f"{side.code}1-{count:04}"
        bag = bags[side.pk]
        return sold_bag(
            side, device_a, staff_a, number=number, seq=count, bag=bag, price=price, at=at, received_at=received_at
        )

    return sell_a_bag
