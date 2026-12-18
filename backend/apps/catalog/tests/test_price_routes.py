"""apps/catalog/tests/test_price_routes.py — a product's prices through its page and its routes (CAT-5, 03 §5.10).

    GET  /api/v1/catalog/products/{id}/    the page: each kipimo's coming prices, who may change them, and the buying
                                           price, only to someone with cost.view

The supplier raises pumba: the bag at 68,000 from Monday. The page shows today's 65,000 and, under it, Monday's. Its
buying price, 1,100 a kilo, and 1,180 from Monday, shows only to whoever holds cost.view on every side it is sold on:
never to a seller, nor to the Order writer, who sets prices but doesn't see what the shop paid (spec §6, 02 §17).

    shop      sides                    who asks
    MFANO     Dawa (D), Vyakula (F)    Baba, the owner (every key); Asha, a seller on Dawa; the writer, an Order
                                       writer on Vyakula (price.change there, no cost.view)

    product              sold on          vipimo and today's prices
    Pumba ya mahindi     Vyakula          Mfuko 50 kg 65,000 (jumla 62,000, floor 60,000); Kilo 1,400
    Chumvi ya madini     Dawa, Vyakula    Kipande 5,000

Fake data only: the repo is public (03 §10).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Product, SellingUnit
from apps.catalog.services import StartingSide, add_product, add_selling_unit, set_cost, set_price
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import StaffMember, User
from apps.people.services import add_staff, grant_permission
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

PRODUCTS = "/api/v1/catalog/products/"
PUMBA = "Pumba ya mahindi"
LICK = "Chumvi ya madini"


def client_for(staff: StaffMember) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)  # type: ignore[arg-type]
    return client


@pytest.fixture
def foods(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def baba(staff_a2: StaffMember, give_role: GiveRole) -> StaffMember:
    give_role(staff_a2, RoleTemplate.OWNER, None)
    return staff_a2


@pytest.fixture
def asha(staff_a: StaffMember, side_a: Side, foods: Side, give_role: GiveRole) -> StaffMember:
    # A seller on both sides, so she sees every product here and none of its money behind the counter.
    give_role(staff_a, RoleTemplate.SELLER, side_a)
    give_role(staff_a, RoleTemplate.SELLER, foods)
    return staff_a


@pytest.fixture
def writer(shop_a: Shop, foods: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone: products and prices there, no buying prices (PPL-3's template).
    user = User.objects.create_user(full_name="Neema Mfano")
    with shop_context(shop_a):
        staff = add_staff(shop=shop_a, user=user, display_name="Neema", by=None)
    give_role(staff, RoleTemplate.ORDER_WRITER, foods)
    return staff


def _unit(item: Product, name: str, factor: str) -> SellingUnit:
    with shop_context(item.shop_id):
        return add_selling_unit(
            item,
            unit_id=uuid.uuid7(),
            name=name,
            word_one="kipimo",
            word_many="vipimo",
            factor=Decimal(factor),
            by=None,
        )


def _price(unit: SellingUnit, retail: str, day: dt.date, jumla: str | None = None, floor: str | None = None) -> None:
    with shop_context(unit.shop_id):
        set_price(
            unit,
            price_id=uuid.uuid7(),
            retail=Decimal(retail),
            jumla=None if jumla is None else Decimal(jumla),
            floor=None if floor is None else Decimal(floor),
            effective_from=day,
            by=None,
        )


def _cost(item: Product, cost: str, day: dt.date) -> None:
    with shop_context(item.shop_id):
        set_cost(item, cost_id=uuid.uuid7(), cost=Decimal(cost), effective_from=day, by=None)


@pytest.fixture
def today(shop_a: Shop) -> dt.date:
    return shop_today(shop_a)


@pytest.fixture
def stock(shop_a: Shop, side_a: Side, foods: Side, today: dt.date) -> Shop:
    with shop_context(shop_a):
        pumba = add_product(
            shop_a, product_id=uuid.uuid7(), name=PUMBA, base_unit="kg", sides=[StartingSide(foods)], by=None
        )
        lick = add_product(
            shop_a,
            product_id=uuid.uuid7(),
            name=LICK,
            base_unit="pcs",
            sides=[StartingSide(side_a), StartingSide(foods)],
            by=None,
        )
    _price(_unit(pumba, "Mfuko 50 kg", "50"), "65000", today, "62000", "60000")
    _price(_unit(pumba, "Kilo", "1"), "1400", today)
    _price(_unit(lick, "Kipande", "1"), "5000", today)
    _cost(pumba, "1100", today)
    return shop_a


def _id(name: str, shop: Shop) -> uuid.UUID:
    with shop_context(shop):
        return Product.objects.get(name=name).pk


def _units(name: str, shop: Shop) -> dict[str, SellingUnit]:
    with shop_context(shop):
        return {unit.name: unit for unit in SellingUnit.objects.filter(product__name=name)}


def page(client: APIClient, name: str, *, shop: Shop) -> Any:
    # The page of the product named, asked by its id, as a tap on its box asks.
    answer = client.get(f"{PRODUCTS}{_id(name, shop)}/")
    assert answer.status_code == 200, answer.json()
    return answer.json()


# --- The page (CAT-5): coming prices, who may change them, the buying price


def test_a_page_holds_each_kipimos_coming_prices(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # Monday's raise shows under the bag, nearest day first; a day's fix, written last, is the one shown for its day,
    # as it is the one that will count (CAT-2). Today's price stays today's. The kilo has none to come.
    monday, next_month = today + dt.timedelta(days=3), today + dt.timedelta(days=30)
    bag = _units(PUMBA, stock)["Mfuko 50 kg"]
    _price(bag, "70000", next_month)
    _price(bag, "69000", monday, "66000", "64000")
    _price(bag, "68000", monday, "65000", "63000")

    units = {unit["name"]: unit for unit in page(client_for(baba), PUMBA, shop=stock)["units"]}

    assert units["Mfuko 50 kg"]["retail"] == "65000.00"
    assert units["Mfuko 50 kg"]["coming"] == [
        {"effective_from": monday.isoformat(), "retail": "68000.00", "jumla": "65000.00", "floor": "63000.00"},
        {"effective_from": next_month.isoformat(), "retail": "70000.00", "jumla": None, "floor": None},
    ]
    assert units["Kilo"]["coming"] == []


def test_a_page_says_who_may_change_prices(
    stock: Shop, baba: StaffMember, writer: StaffMember, asha: StaffMember
) -> None:
    # Badilisha bei shows to whoever holds price.change on every side the product is sold on, as change_prices asks:
    # the writer for Vyakula's pumba, not for the lick Dawa sells too; never a seller.
    assert page(client_for(baba), LICK, shop=stock)["may_change_prices"] is True
    assert page(client_for(writer), PUMBA, shop=stock)["may_change_prices"] is True
    assert page(client_for(writer), LICK, shop=stock)["may_change_prices"] is False
    assert page(client_for(asha), PUMBA, shop=stock)["may_change_prices"] is False


def test_a_page_holds_the_buying_price_only_with_cost_view(
    stock: Shop, baba: StaffMember, writer: StaffMember, asha: StaffMember, today: dt.date
) -> None:
    # Today's buying price and Monday's, to the owner. The writer and the seller get none at all: `buying` is null,
    # and the amount is nowhere in what they are sent (02 §17).
    monday = today + dt.timedelta(days=3)
    with shop_context(stock):
        pumba = Product.objects.get(name=PUMBA)
    _cost(pumba, "1180", monday)

    assert page(client_for(baba), PUMBA, shop=stock)["buying"] == {
        "today": {"effective_from": today.isoformat(), "cost": "1100.00"},
        "coming": [{"effective_from": monday.isoformat(), "cost": "1180.00"}],
    }
    for staff in (writer, asha):
        answer = client_for(staff).get(f"{PRODUCTS}{pumba.pk}/")
        assert answer.json()["buying"] is None
        assert "1100" not in answer.content.decode() and "1180" not in answer.content.decode()


def test_a_page_with_no_buying_price_says_so(stock: Shop, baba: StaffMember) -> None:
    # The lick has no buying price yet: unknown, never a guess (ADR-0011); the owner still gets the card, empty.
    assert page(client_for(baba), LICK, shop=stock)["buying"] == {"today": None, "coming": []}


def test_a_page_says_who_may_set_the_buying_price(
    stock: Shop, foods: Side, baba: StaffMember, writer: StaffMember, asha: StaffMember
) -> None:
    # The card's Badilisha needs cost.view and price.change both, as set_cost asks: the owner; not the writer, who
    # holds price.change alone, until cost.view is given them too; never a seller.
    assert page(client_for(baba), PUMBA, shop=stock)["may_set_cost"] is True
    assert page(client_for(asha), PUMBA, shop=stock)["may_set_cost"] is False
    assert page(client_for(writer), PUMBA, shop=stock)["may_set_cost"] is False
    with shop_context(stock):
        grant_permission(writer, Permission.COST_VIEW, side=foods, by=None)
    assert page(client_for(writer), PUMBA, shop=stock)["may_set_cost"] is True
