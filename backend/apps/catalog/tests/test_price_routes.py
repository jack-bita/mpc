"""apps/catalog/tests/test_price_routes.py — a product's prices through its page and its routes (CAT-5, 03 §5.10).

    GET  /api/v1/catalog/products/{id}/          the page: each kipimo's coming prices, who may change them, and the
                                                 buying price, only to someone with cost.view
    POST /api/v1/catalog/products/{id}/prices/   Badilisha bei: new prices for its vipimo from one day, all or none
    POST /api/v1/catalog/products/{id}/cost/     Bei ya kununua: its buying price from a day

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
from django.db import transaction
from rest_framework.test import APIClient

from apps.catalog.models import Price, Product, ProductCost, SellingUnit
from apps.catalog.services import (
    NewPrice,
    StartingSide,
    add_product,
    add_selling_unit,
    change_prices,
    set_cost,
    set_price,
    write_units,
)
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import StaffMember, User
from apps.people.services import add_staff, grant_permission
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side
from tests.concurrency import in_another_transaction, wait_until_someone_waits_for_me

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
def the_four_units() -> None:
    # A test that really commits (transaction=True) runs after tests that empty every table, the units included, so it
    # writes them back before its products are made (write_units). Asked first, through usefixtures.
    write_units()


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
        # As the API writes money, with its two places: a bare "1100" can turn up inside a random id's hex by chance.
        assert "1100.00" not in answer.content.decode() and "1180.00" not in answer.content.decode()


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


# --- Badilisha bei and Bei ya kununua through the route (CAT-5)
#
#     POST /api/v1/catalog/products/{id}/prices/   the Sheet's day, note, and each kipimo's new prices, all or none
#     POST /api/v1/catalog/products/{id}/cost/     the buying price per base unit from a day
#
# Each answers with the product's page, so the screen shows the change at once. A send whose answer was lost, sent
# again, answers the page again and saves nothing more (ADR-0007): the prices' first price_id, or the buying price's
# id, names the send.


def _prices_sent(shop: Shop, day: dt.date, *rows: tuple[str, str, str | None, str | None], note: str = "") -> Any:
    # Badilisha bei's send: each row a kipimo of Pumba by its name, with its retail, jumla and floor, and new ids.
    units = _units(PUMBA, shop)
    return {
        "effective_from": day.isoformat(),
        "note": note,
        "prices": [
            {
                "unit": str(units[name].pk),
                "price_id": str(uuid.uuid7()),
                "retail": retail,
                "jumla": jumla,
                "floor": floor,
            }
            for name, retail, jumla, floor in rows
        ],
    }


def _prices_route(name: str, shop: Shop) -> str:
    return f"{PRODUCTS}{_id(name, shop)}/prices/"


def _cost_route(name: str, shop: Shop) -> str:
    return f"{PRODUCTS}{_id(name, shop)}/cost/"


def _cost_sent(day: dt.date, cost: str = "1180") -> Any:
    return {"id": str(uuid.uuid7()), "cost": cost, "effective_from": day.isoformat()}


def _price_rows(shop: Shop) -> int:
    with shop_context(shop):
        return Price.objects.count()


def _cost_rows(shop: Shop) -> int:
    with shop_context(shop):
        return ProductCost.objects.count()


def test_badilisha_bei_sets_the_bag_and_the_kilo_from_monday(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # One send, two prices from Monday, answered with the page: today's prices stay, Monday's show under each.
    monday = today + dt.timedelta(days=3)
    sent = _prices_sent(stock, monday, ("Mfuko 50 kg", "68000", "65000", "63000"), ("Kilo", "1450", None, None))
    answer = client_for(baba).post(_prices_route(PUMBA, stock), sent, format="json")

    assert answer.status_code == 200, answer.json()
    units = {unit["name"]: unit for unit in answer.json()["units"]}
    assert (units["Mfuko 50 kg"]["retail"], units["Kilo"]["retail"]) == ("65000.00", "1400.00")
    assert [row["retail"] for row in units["Mfuko 50 kg"]["coming"]] == ["68000.00"]
    assert [row["retail"] for row in units["Kilo"]["coming"]] == ["1450.00"]


def test_the_same_prices_sent_twice_make_one_set(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # The answer was lost on a slow line, and the phone sends the same Sheet again: two prices, not four.
    sent = _prices_sent(stock, today, ("Mfuko 50 kg", "66000", None, None), ("Kilo", "1450", None, None))
    first = client_for(baba).post(_prices_route(PUMBA, stock), sent, format="json")
    again = client_for(baba).post(_prices_route(PUMBA, stock), sent, format="json")

    assert (first.status_code, again.status_code) == (200, 200)
    assert first.json() == again.json()
    assert _price_rows(stock) == 3 + 2


def test_more_prices_than_a_product_could_have_are_refused_unread(
    stock: Shop, baba: StaffMember, today: dt.date
) -> None:
    # CAT-5's review: a product has a few vipimo, never a hundred. A longer list is refused by its length, before any
    # row is read, so a huge body never builds a huge answer of a mistake per row.
    one = _prices_sent(stock, today, ("Kilo", "1450", None, None))["prices"][0]
    sent = _prices_sent(stock, today) | {"prices": [one | {"price_id": str(uuid.uuid7())} for _ in range(101)]}
    refused = client_for(baba).post(_prices_route(PUMBA, stock), sent, format="json")

    assert refused.status_code == 400
    assert refused.json()["fields"] == {"prices": ["max_length"]}
    assert _price_rows(stock) == 3


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("the_four_units")
def test_the_same_prices_sent_twice_at_once_make_one_set(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # CAT-5's review: the first copy has saved and not yet committed when the second arrives, so the second can't see
    # it and goes on to save, waiting on the product's lock. Once the first commits, the second's price id is taken;
    # the route looks again, finds the send saved, and answers the page: one price, not two (_once).
    sent = _prices_sent(stock, today, ("Kilo", "1450", None, None))
    route = _prices_route(PUMBA, stock)
    row = sent["prices"][0]

    def the_second_send() -> object:
        return client_for(baba).post(route, sent, format="json")

    with shop_context(stock), transaction.atomic():
        change_prices(
            Product.objects.get(pk=_id(PUMBA, stock)),
            effective_from=today,
            prices=[
                NewPrice(unit_id=uuid.UUID(row["unit"]), price_id=uuid.UUID(row["price_id"]), retail=Decimal("1450"))
            ],
            by=baba,
        )
        second, ended = in_another_transaction(the_second_send)
        wait_until_someone_waits_for_me()
    second.join(timeout=5)

    assert not second.is_alive(), "The second send still waits after the first committed."
    answer = ended[0]
    assert answer.status_code == 200, answer.json()  # type: ignore[attr-defined]
    assert _price_rows(stock) == 3 + 1


def test_a_price_mistake_comes_beside_its_box(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # The service's codes, each beside its box, the kipimo's by its place in the list; the day's beside the day's.
    client = client_for(baba)
    floor_high = _prices_sent(stock, today, ("Mfuko 50 kg", "68000", None, None), ("Kilo", "1450", None, "1500"))
    yesterday = _prices_sent(stock, today - dt.timedelta(days=1), ("Kilo", "1450", None, None))

    assert client.post(_prices_route(PUMBA, stock), floor_high, format="json").json()["fields"] == {
        "prices.1.floor": ["price.floor_above_retail"]
    }
    assert client.post(_prices_route(PUMBA, stock), yesterday, format="json").json()["fields"] == {
        "effective_from": ["price.date_past"]
    }
    assert _price_rows(stock) == 3


def test_an_order_writer_on_foods_prices_only_a_foods_product(stock: Shop, writer: StaffMember, today: dt.date) -> None:
    # price.change on every side the product is sold on: Pumba, Vyakula's alone, yes; the lick, Dawa's too, no.
    client = client_for(writer)
    pumba = _prices_sent(stock, today, ("Kilo", "1450", None, None))
    lick_unit = _units(LICK, stock)["Kipande"]
    lick = {
        "effective_from": today.isoformat(),
        "note": "",
        "prices": [{"unit": str(lick_unit.pk), "price_id": str(uuid.uuid7()), "retail": "5500"}],
    }
    assert client.post(_prices_route(PUMBA, stock), pumba, format="json").status_code == 200
    assert client.post(_prices_route(LICK, stock), lick, format="json").status_code == 403
    assert _price_rows(stock) == 4


def test_a_seller_changes_no_price(stock: Shop, asha: StaffMember, today: dt.date) -> None:
    # A seller holds price.change nowhere: refused before the send is read, and nothing saved.
    sent = _prices_sent(stock, today, ("Kilo", "1", None, None))
    assert client_for(asha).post(_prices_route(PUMBA, stock), sent, format="json").status_code == 403
    assert _price_rows(stock) == 3


def test_bei_ya_kununua_sets_the_buying_price_from_monday(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    monday = today + dt.timedelta(days=3)
    answer = client_for(baba).post(_cost_route(PUMBA, stock), _cost_sent(monday), format="json")

    assert answer.status_code == 200, answer.json()
    assert answer.json()["buying"] == {
        "today": {"effective_from": today.isoformat(), "cost": "1100.00"},
        "coming": [{"effective_from": monday.isoformat(), "cost": "1180.00"}],
    }


def test_the_same_buying_price_sent_twice_makes_one(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    sent = _cost_sent(today)
    first = client_for(baba).post(_cost_route(PUMBA, stock), sent, format="json")
    again = client_for(baba).post(_cost_route(PUMBA, stock), sent, format="json")

    assert (first.status_code, again.status_code) == (200, 200)
    assert first.json() == again.json()
    assert _cost_rows(stock) == 2


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("the_four_units")
def test_the_same_buying_price_sent_twice_at_once_makes_one(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # CAT-5's review, as for the prices: the second copy waits on the product's lock, finds the id taken once the first
    # commits, looks again, and answers the page.
    sent = _cost_sent(today)
    route = _cost_route(PUMBA, stock)

    def the_second_send() -> object:
        return client_for(baba).post(route, sent, format="json")

    with shop_context(stock), transaction.atomic():
        set_cost(
            Product.objects.get(pk=_id(PUMBA, stock)),
            cost_id=uuid.UUID(sent["id"]),
            cost=Decimal(sent["cost"]),
            effective_from=today,
            by=baba,
        )
        second, ended = in_another_transaction(the_second_send)
        wait_until_someone_waits_for_me()
    second.join(timeout=5)

    assert not second.is_alive(), "The second send still waits after the first committed."
    answer = ended[0]
    assert answer.status_code == 200, answer.json()  # type: ignore[attr-defined]
    assert _cost_rows(stock) == 2


def test_a_buying_price_mistake_comes_beside_its_box(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    client = client_for(baba)
    assert client.post(_cost_route(PUMBA, stock), _cost_sent(today, "1100.50"), format="json").json()["fields"] == {
        "cost": ["product_cost.amount_invalid"]
    }
    assert client.post(_cost_route(PUMBA, stock), _cost_sent(today - dt.timedelta(days=1)), format="json").json()[
        "fields"
    ] == {"effective_from": ["product_cost.date_past"]}


def test_a_buying_price_id_taken_is_said_beside_the_id(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # The id of another product's buying price: not a repeat of this send, so said as the id taken, nothing saved.
    client = client_for(baba)
    sent = _cost_sent(today)
    assert client.post(_cost_route(PUMBA, stock), sent, format="json").status_code == 200
    refused = client.post(_cost_route(LICK, stock), sent, format="json")
    assert (refused.status_code, refused.json()["fields"]) == (400, {"id": ["id.taken"]})
    assert _cost_rows(stock) == 2


def test_only_both_keys_set_a_buying_price(
    stock: Shop, foods: Side, writer: StaffMember, asha: StaffMember, today: dt.date
) -> None:
    # The writer holds price.change and no cost.view: refused, as typing what one can't see is not enough. A seller
    # holds neither. Nothing saved, and no amount in either refusal.
    for staff in (writer, asha):
        refused = client_for(staff).post(_cost_route(PUMBA, stock), _cost_sent(today), format="json")
        assert refused.status_code == 403
        assert "1100.00" not in refused.content.decode()
    assert _cost_rows(stock) == 1
    with shop_context(stock):
        grant_permission(writer, Permission.COST_VIEW, side=foods, by=None)
    assert client_for(writer).post(_cost_route(PUMBA, stock), _cost_sent(today), format="json").status_code == 200


def test_a_product_on_a_side_not_seen_takes_no_price(
    stock: Shop, side_a: Side, today: dt.date, give_role: GiveRole
) -> None:
    # Someone who sees Dawa alone doesn't see Pumba, Vyakula's: "not found", as if it were not there (03 §5.4).
    with shop_context(stock):
        user = User.objects.create_user(full_name="Juma Mfano")
        juma = add_staff(shop=stock, user=user, display_name="Juma", by=None)
    give_role(juma, RoleTemplate.MANAGER, side_a)
    client = client_for(juma)
    sent = _prices_sent(stock, today, ("Kilo", "1450", None, None))
    assert client.post(_prices_route(PUMBA, stock), sent, format="json").status_code == 404
    assert client.post(_cost_route(PUMBA, stock), _cost_sent(today), format="json").status_code == 404


# --- Historia ya bei through the route (CAT-5)
#
#     GET /api/v1/catalog/products/{id}/price-history/   every price of its vipimo, newest day first, 50 at a time
#     GET /api/v1/catalog/products/{id}/cost-history/    every buying price, the same way, only with cost.view
#
# Two lists, each with its own pages: the prices for whoever sees the product, as today's are on Bidhaa; the buying
# prices behind cost.view on every side it is sold on, as buying_price asks, refused before any row is read.


def _history(client: APIClient, name: str, shop: Shop, which: str = "price-history", **query: str) -> Any:
    return client.get(f"{PRODUCTS}{_id(name, shop)}/{which}/", query)


def test_price_history_lists_every_price_newest_day_first(
    stock: Shop, baba: StaffMember, asha: StaffMember, today: dt.date
) -> None:
    # Today's first prices, set by the system (the seed's way: by Mfumo), then Monday's raise, by Baba, with his note.
    # Newest day first, and on one day the row written last first, as it is the one that counts. A seller sees it too:
    # prices are no secret at the counter.
    monday = today + dt.timedelta(days=3)
    sent = _prices_sent(stock, monday, ("Mfuko 50 kg", "68000", "65000", "63000"), note="Bei mpya ya msambazaji")
    assert client_for(baba).post(_prices_route(PUMBA, stock), sent, format="json").status_code == 200

    answer = _history(client_for(asha), PUMBA, stock)

    assert answer.status_code == 200, answer.json()
    assert [
        (row["effective_from"], row["unit_name"], row["retail"], row["jumla"], row["floor"], row["note"], row["set_by"])
        for row in answer.json()["results"]
    ] == [
        (monday.isoformat(), "Mfuko 50 kg", "68000.00", "65000.00", "63000.00", "Bei mpya ya msambazaji", "Staff A2"),
        (today.isoformat(), "Kilo", "1400.00", None, None, "", None),
        (today.isoformat(), "Mfuko 50 kg", "65000.00", "62000.00", "60000.00", "", None),
    ]
    assert answer.json()["next"] is None
    assert "1100.00" not in answer.content.decode()


def test_price_history_comes_fifty_at_a_time(stock: Shop, baba: StaffMember, today: dt.date) -> None:
    # A product priced every week for a year has 52 rows and more: the page holds 50, and names the next.
    kilo = _units(PUMBA, stock)["Kilo"]
    for week in range(1, 50):
        _price(kilo, str(1400 + week), today + dt.timedelta(days=7 * week))
    client = client_for(baba)

    first = _history(client, PUMBA, stock).json()
    rest = client.get(first["next"]).json()

    assert (len(first["results"]), len(rest["results"])) == (50, 1)
    assert rest["results"][0]["retail"] == "65000.00"


def test_cost_history_only_with_cost_view(
    stock: Shop, baba: StaffMember, writer: StaffMember, asha: StaffMember, today: dt.date
) -> None:
    # The owner sees each buying price, where it came from and who set it. The writer, who sets prices, and the seller
    # are refused before any row is read, and the refusal holds no amount.
    assert client_for(baba).post(_cost_route(PUMBA, stock), _cost_sent(today, "1150"), format="json").status_code == 200

    answer = _history(client_for(baba), PUMBA, stock, "cost-history")
    assert answer.status_code == 200, answer.json()
    assert [(row["cost"], row["came_from"], row["set_by"]) for row in answer.json()["results"]] == [
        ("1150.00", "manual", "Staff A2"),
        ("1100.00", "manual", None),
    ]
    for staff in (writer, asha):
        refused = _history(client_for(staff), PUMBA, stock, "cost-history")
        assert refused.status_code == 403
        assert "1100.00" not in refused.content.decode() and "1150.00" not in refused.content.decode()


def test_cost_history_needs_cost_view_on_every_side(stock: Shop, foods: Side, writer: StaffMember) -> None:
    # Given cost.view on Vyakula, the writer sees Pumba's buying prices, Vyakula's alone, and not the lick's, which
    # Dawa sells too (Jack, CAT-1: B).
    with shop_context(stock):
        grant_permission(writer, Permission.COST_VIEW, side=foods, by=None)
    assert _history(client_for(writer), PUMBA, stock, "cost-history").status_code == 200
    assert _history(client_for(writer), LICK, stock, "cost-history").status_code == 403


def test_a_product_on_a_side_not_seen_has_no_history(
    stock: Shop, side_a: Side, today: dt.date, give_role: GiveRole
) -> None:
    with shop_context(stock):
        user = User.objects.create_user(full_name="Juma Mfano")
        juma = add_staff(shop=stock, user=user, display_name="Juma", by=None)
    give_role(juma, RoleTemplate.MANAGER, side_a)
    assert _history(client_for(juma), PUMBA, stock).status_code == 404
    assert _history(client_for(juma), PUMBA, stock, "cost-history").status_code == 404
