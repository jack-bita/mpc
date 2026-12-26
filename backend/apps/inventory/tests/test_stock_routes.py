"""apps/inventory/tests/test_stock_routes.py — what is left of each product, as *Mzigo* reads it (STK-10, 03 §5.15).

    GET /api/v1/inventory/stock/?side=<Dawa>                      Dawa's products with what is left, A to Z, 20 a page
    GET /api/v1/inventory/stock/?side=<Dawa>&order=za&size=10&page=2&q=kupe
    GET /api/v1/inventory/stock/<Ivermectin>/                     what each side holds of it, and each lot with its date

    shop      sides                    who asks
    MFANO     Dawa (D), Vyakula (F)    Baba, the owner; Asha, a seller on Dawa; Baraka, a seller on Vyakula

Whoever works on a side sees that side's stock, a seller too (Jack, STK-10: A), as *Uza* shows it to them one product at
a time. Each number is the stock book's own (S1): the tests post to the book, never to a total. Fake data only: the repo
is public (03 §10).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.db.models import Sum
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Product, ProductSide, TagGroup
from apps.catalog.services import (
    StartingSide,
    add_product,
    add_selling_unit,
    add_tag,
    archive_product,
    change_product_side,
)
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import shop_context
from apps.inventory.models import MovementType, StockMovement
from apps.inventory.services import StockLine, find_or_add_batch, post_movements
from apps.people.models import StaffMember, User
from apps.people.services import add_staff, suspend
from apps.shops.models import Shop, Side, StockLocation
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

STOCK = "/api/v1/inventory/stock/"
SOON = dt.date(2027, 1, 18)
LATER = dt.date(2028, 1, 28)


def client_for(staff: StaffMember) -> APIClient:
    # The office, logged in as `staff` with the roles they hold, and no more: the shared staff clients hold every key,
    # so they can't show who is refused.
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
def asha(staff_a: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    give_role(staff_a, RoleTemplate.SELLER, side_a)
    return staff_a


@pytest.fixture
def baraka(shop_a: Shop, foods: Side, give_role: GiveRole) -> StaffMember:
    user = User.objects.create_user(full_name="Baraka Mfano")
    with shop_context(shop_a):
        staff = add_staff(shop=shop_a, user=user, display_name="Baraka", by=None)
    give_role(staff, RoleTemplate.SELLER, foods)
    return staff


def product(
    name: str,
    *sides: Side,
    unit: str = "kg",
    sold_as: Iterable[tuple[str, str, str]] = (),
    lots: bool = False,
    tag: str | None = None,
) -> Product:
    # A product of the sides' shop, with its vipimo as (size, word for one, word for many), the first its default.
    with shop_context(sides[0].shop_id):
        shop = sides[0].shop
        tags = [] if tag is None else [add_tag(shop, tag_id=uuid.uuid7(), group=TagGroup.USE, name=tag, by=None)]
        item = add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit=unit,
            sides=[StartingSide(side) for side in sides],
            tags=tags,
            tracks_batches=lots,
            by=None,
        )
        for factor, one, many in sold_as:
            add_selling_unit(
                item,
                unit_id=uuid.uuid7(),
                name=f"{one} {factor}",
                word_one=one,
                word_many=many,
                factor=Decimal(factor),
                is_weighed=one == "kilo",
                by=None,
            )
        return item


def moves(
    item: Product,
    side: Side,
    quantity: str,
    *,
    lot: str | None = None,
    ends: dt.date | None = None,
    type: MovementType = MovementType.RECEIPT,
) -> None:
    # Goods in, or out, through the stock's own service, so the book and its totals move together.
    with shop_context(item.shop_id):
        batch = (
            None
            if lot is None
            else find_or_add_batch(
                item,
                lot_number=lot,
                expiry_date=ends,
                received_at=timezone.now(),
                by=None,
                unit_cost=Decimal(98765),
            )
        )
        post_movements(
            type=type,
            lines=[StockLine(StockLocation.objects.get(side=side, is_default=True), item, Decimal(quantity), batch)],
            source_type="test_document",
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )


def sold(item: Product, side: Side, quantity: str, *, lot: str | None = None, ends: dt.date | None = None) -> None:
    moves(item, side, f"-{quantity}", lot=lot, ends=ends, type=MovementType.SALE)


def asked(staff: StaffMember, side: Side, **query: Any) -> Any:
    response = client_for(staff).get(STOCK, {"side": str(side.pk), **query})
    assert response.status_code == 200, response.json()
    return response.json()


def names(answer: Any) -> list[str]:
    return [row["name"] for row in answer["rows"]]


def left(answer: Any) -> dict[str, str]:
    return {row["name"]: row["quantity"] for row in answer["rows"]}


# --- What a row says


def test_a_row_says_what_is_left_and_when_the_first_lot_expires(shop_a: Shop, side_a: Side, asha: StaffMember) -> None:
    # Written out whole, so nothing else is in the answer: no buying price, the product's or a lot's, which is behind
    # `cost.view` (02 §5). The quantity in the base unit, and the vipimo beside it: the app writes "chupa 28" itself, as
    # *Uza* does (stockText), so the two never part.
    item = product("Ivermectin 1% 50 ml", side_a, unit="L", sold_as=[("0.05", "chupa", "chupa")], lots=True)
    moves(item, side_a, "1", lot="IVM-021", ends=LATER)
    moves(item, side_a, "0.4", lot="IVM-014", ends=SOON)

    assert asked(asha, side_a) == {
        "today": shop_today(shop_a).isoformat(),
        "count": 1,
        "page": 1,
        "pages": 1,
        "size": 20,
        "close": False,
        "rows": [
            {
                "id": str(item.pk),
                "name": "Ivermectin 1% 50 ml",
                "sold_here": True,
                "base_unit": "L",
                "units": [
                    {
                        "factor": "0.050",
                        "word_one": "chupa",
                        "word_many": "chupa",
                        "is_weighed": False,
                        "is_default": True,
                    }
                ],
                "quantity": "1.400",
                "lots": 2,
                "first_expiry": "2027-01-18",
            }
        ],
    }


def test_a_lot_sold_out_no_longer_counts_nor_its_date(side_a: Side, asha: StaffMember) -> None:
    # The lot that ended first is gone from the shelf: its date would send someone looking for bottles nobody has.
    item = product("Ivermectin", side_a, unit="L", lots=True)
    moves(item, side_a, "8", lot="IVM-014", ends=SOON)
    moves(item, side_a, "20", lot="IVM-021", ends=LATER)
    sold(item, side_a, "8", lot="IVM-014", ends=SOON)

    (row,) = asked(asha, side_a)["rows"]

    assert (row["quantity"], row["lots"], row["first_expiry"]) == ("20.000", 1, "2028-01-28")


def test_a_lot_with_no_date_is_counted_and_gives_none(side_a: Side, asha: StaffMember) -> None:
    # Nobody could read its date: unknown, never a guess (02 §7). Beside a lot with a date, the date that is known.
    item = product("Albendazole", side_a, unit="L", lots=True)
    moves(item, side_a, "3", lot="ALB-1", ends=None)
    (row,) = asked(asha, side_a)["rows"]
    assert (row["lots"], row["first_expiry"]) == (1, None)

    moves(item, side_a, "5", lot="ALB-2", ends=LATER)
    (row,) = asked(asha, side_a)["rows"]
    assert (row["lots"], row["first_expiry"]) == (2, "2028-01-28")


def test_a_product_with_nothing_left_or_never_delivered_says_zero(side_a: Side, asha: StaffMember) -> None:
    # Listed all the same: that it is finished is what Baba looks for.
    finished = product("Cypermethrin", side_a)
    moves(finished, side_a, "18")
    sold(finished, side_a, "18")
    product("Molasses", side_a, unit="L")  # no kipimo and no goods yet

    assert left(asked(asha, side_a)) == {"Cypermethrin": "0.000", "Molasses": "0.000"}


def test_below_zero_is_said_as_it_is(side_a: Side, asha: StaffMember) -> None:
    # The number never blocks a real sale (D10), so a shelf can owe goods until someone counts it.
    item = product("Pumba", side_a)
    sold(item, side_a, "120")

    assert left(asked(asha, side_a)) == {"Pumba": "-120.000"}


def test_every_number_equals_the_stock_book(shop_a: Shop, side_a: Side, foods: Side, baba: StaffMember) -> None:
    # E1's pumba among others, on two shelves: each row is its product's lines on that shelf, added up (S1).
    pumba = product("Pumba ya mahindi", side_a, foods, sold_as=[("50", "mfuko", "mifuko"), ("1", "kilo", "kilo")])
    dip = product("Dawa ya kuogesha", side_a, unit="L", lots=True)
    for quantity in ("1000", "500"):
        moves(pumba, foods, quantity)
    for quantity in ("150", "12.5", "2"):
        sold(pumba, foods, quantity)
    moves(pumba, side_a, "75.25")
    moves(dip, side_a, "3.125", lot="A", ends=SOON)
    moves(dip, side_a, "0.875", lot="B", ends=LATER)

    for side in (side_a, foods):
        with shop_context(shop_a):
            book = {
                line["product__name"]: line["total"]
                for line in StockMovement.objects.filter(location__side=side)
                .values("product__name")
                .annotate(total=Sum("quantity"))
            }
        assert {name: Decimal(quantity) for name, quantity in left(asked(baba, side)).items()} == book
    assert left(asked(baba, foods)) == {"Pumba ya mahindi": "1335.500"}


# --- Which products


def test_each_side_has_its_own_shelf(side_a: Side, foods: Side, baba: StaffMember) -> None:
    lick = product("Chumvi ya madini", side_a, foods)
    product("Amitraz", side_a)
    moves(lick, side_a, "72")
    moves(lick, foods, "82")

    assert left(asked(baba, side_a)) == {"Amitraz": "0.000", "Chumvi ya madini": "72.000"}
    assert left(asked(baba, foods)) == {"Chumvi ya madini": "82.000"}


def test_goods_no_longer_sold_stay_until_the_shelf_is_empty(
    shop_a: Shop, side_a: Side, foods: Side, baba: StaffMember
) -> None:
    # Eighteen bottles of a product the shop has stopped selling are still on the shelf: left out, nobody would know.
    # Stopped with an empty shelf, there is nothing to say.
    stopped = product("Cypermethrin", side_a)
    gone = product("Dawa ya zamani", side_a)
    off_here = product("Chumvi", side_a, foods)
    moves(stopped, side_a, "18")
    moves(off_here, side_a, "4")
    with shop_context(shop_a):
        for item in (stopped, gone):
            archive_product(item, version=item.version, reason="Haiji tena", by=None)
        row = ProductSide.objects.get(product=off_here, side=side_a)
        change_product_side(
            row,
            version=row.version,
            sold_here=False,
            shelf_label=row.shelf_label,
            reorder_level=row.reorder_level,
            reorder_qty=row.reorder_qty,
            by=None,
        )

    answer = asked(baba, side_a)

    assert [(row["name"], row["sold_here"], row["quantity"]) for row in answer["rows"]] == [
        ("Chumvi", False, "4.000"),
        ("Cypermethrin", False, "18.000"),
    ]
    assert [(row["name"], row["sold_here"]) for row in asked(baba, foods)["rows"]] == [("Chumvi", True)]

    sold(stopped, side_a, "18")
    assert names(asked(baba, side_a)) == ["Chumvi"]


def test_a_search_finds_as_bidhaa_does_on_this_side_alone(side_a: Side, foods: Side, baba: StaffMember) -> None:
    product("Amitraz", side_a, tag="Kupe")
    product("Pumba ya mahindi", foods)
    product("Pumba ya ngano", side_a)

    by_tag = asked(baba, side_a, q="kupe")
    assert (names(by_tag), by_tag["count"], by_tag["close"]) == (["Amitraz"], 1, False)
    # Vyakula's pumba is not on Dawa's list, even for someone who sees both.
    assert names(asked(baba, side_a, q="pumba")) == ["Pumba ya ngano"]
    # A letter missing: what comes close, and said so.
    near = asked(baba, side_a, q="pmba")
    assert (names(near), near["close"]) == (["Pumba ya ngano"], True)
    nothing = asked(baba, side_a, q="trekta")
    assert (nothing["rows"], nothing["count"], nothing["page"], nothing["pages"]) == ([], 0, 1, 1)


# --- Panga: the order, and how many


def test_a_to_z_whatever_the_letter_case_and_z_to_a(side_a: Side, asha: StaffMember) -> None:
    for name in ("sindano", "Amitraz", "Pumba", "chumvi"):
        product(name, side_a)

    a_to_z = ["Amitraz", "chumvi", "Pumba", "sindano"]
    assert names(asked(asha, side_a)) == a_to_z
    assert names(asked(asha, side_a, order="az")) == a_to_z
    assert names(asked(asha, side_a, order="za")) == a_to_z[::-1]


def test_a_page_holds_as_many_as_asked(side_a: Side, asha: StaffMember) -> None:
    every = [f"Bidhaa {number:02}" for number in range(1, 24)]
    for name in every:
        product(name, side_a)

    first = asked(asha, side_a, size=10)
    assert (names(first), first["count"], first["page"], first["pages"]) == (every[:10], 23, 1, 3)
    last = asked(asha, side_a, size=10, page=3)
    assert (names(last), last["page"], last["size"]) == (every[20:], 3, 10)
    # Twenty when nobody chose, and fifty hold them all.
    assert names(asked(asha, side_a)) == every[:20]
    assert (names(asked(asha, side_a, size=50)), asked(asha, side_a, size=100)["pages"]) == (every, 1)
    # A page past the end is the last one, as when a search or a stopped product shortened the list meanwhile.
    past = asked(asha, side_a, size=10, page=9)
    assert (names(past), past["page"]) == (every[20:], 3)


@pytest.mark.parametrize(
    ("query", "box"),
    [
        ({"size": 7}, "size"),
        ({"size": 1000}, "size"),
        ({"size": "zote"}, "size"),
        ({"order": "price"}, "order"),
        ({"page": 0}, "page"),
        ({"side": "dawa"}, "side"),
        ({"q": "a" * 101}, "q"),
    ],
)
def test_an_address_typed_wrong_is_refused_beside_its_name(
    side_a: Side, asha: StaffMember, query: dict[str, Any], box: str
) -> None:
    # Only the four sizes: a size of a million would read the whole shop at once.
    response = client_for(asha).get(STOCK, {"side": str(side_a.pk), **query})

    assert response.status_code == 400
    assert list(response.json()["fields"]) == [box]


def test_the_side_is_asked_for(asha: StaffMember) -> None:
    response = client_for(asha).get(STOCK)
    assert response.status_code == 400
    assert list(response.json()["fields"]) == ["side"]


# --- Who sees it


def test_a_seller_sees_their_own_side_alone(
    side_a: Side, foods: Side, asha: StaffMember, baraka: StaffMember, baba: StaffMember
) -> None:
    moves(product("Amitraz", side_a), side_a, "41")
    moves(product("Pumba", foods), foods, "500")

    assert names(asked(asha, side_a)) == ["Amitraz"]
    assert names(asked(baraka, foods)) == ["Pumba"]
    assert [names(asked(baba, side)) for side in (side_a, foods)] == [["Amitraz"], ["Pumba"]]
    # The other side answers nothing, as a side the shop doesn't have would (03 §5.4).
    for staff, side in ((asha, foods), (baraka, side_a)):
        hidden = asked(staff, side)
        assert (hidden["rows"], hidden["count"]) == ([], 0)


def test_a_product_of_both_sides_tells_a_seller_nothing_of_the_other(
    side_a: Side, foods: Side, asha: StaffMember, baba: StaffMember
) -> None:
    # The salt is on Asha's own list, so she may see the product, but never how much of it Foods holds.
    salt = product("Chumvi", side_a, foods)
    moves(salt, side_a, "36")
    moves(salt, foods, "41")

    assert left(asked(baba, foods)) == {"Chumvi": "41.000"}
    assert left(asked(asha, side_a)) == {"Chumvi": "36.000"}
    assert left(asked(asha, foods)) == {}
    assert left(asked(asha, foods, q="chumvi")) == {}


def test_another_shops_side_and_a_suspended_seller_get_nothing(
    shop_a: Shop, side_a: Side, side_b: Side, asha: StaffMember, baba: StaffMember
) -> None:
    moves(product("Dawa ya jirani", side_b), side_b, "9")
    unknown = Side(pk=uuid.uuid7())
    # The very same answer for a neighbour's side as for an id no shop has.
    assert asked(baba, side_b) == asked(baba, unknown)
    assert asked(baba, side_b)["rows"] == []

    moves(product("Amitraz", side_a), side_a, "41")
    assert names(asked(asha, side_a)) == ["Amitraz"]
    with shop_context(shop_a):
        suspend(asha, reason="Likizo", by=baba)
    asha.refresh_from_db()
    # Suspended, she sees no side, her own included.
    assert asked(asha, side_a)["rows"] == []


# --- One product, with its lots


def one(staff: StaffMember, item: Product) -> Any:
    response = client_for(staff).get(f"{STOCK}{item.pk}/")
    assert response.status_code == 200, response.json()
    return response.json()


def lots(answer: Any) -> list[tuple[str, str | None, str]]:
    # The lots of the first side answered, as the page reads them, top to bottom.
    return [(lot["lot_number"], lot["expiry_date"], lot["quantity"]) for lot in answer["sides"][0]["lots"]]


def test_a_product_says_each_lot_and_when_it_expires(shop_a: Shop, side_a: Side, asha: StaffMember) -> None:
    # Two boxes of one medicine, a year apart: which one ends first is what the page is for. Written out whole, as the
    # list's row above, so no lot's buying price is in the answer.
    item = product("Ivermectin 1% 50 ml", side_a, unit="L", sold_as=[("0.05", "chupa", "chupa")], lots=True)
    moves(item, side_a, "1", lot="IVM-021", ends=LATER)
    moves(item, side_a, "0.4", lot="IVM-014", ends=SOON)

    answer = one(asha, item)

    (dawa,) = answer["sides"]
    ids = [lot.pop("id") for lot in dawa["lots"]]
    assert len(set(ids)) == 2
    assert answer == {
        "id": str(item.pk),
        "name": "Ivermectin 1% 50 ml",
        "today": shop_today(shop_a).isoformat(),
        "base_unit": "L",
        "units": [
            {"factor": "0.050", "word_one": "chupa", "word_many": "chupa", "is_weighed": False, "is_default": True}
        ],
        "quantity": "1.400",
        "on_bidhaa": True,
        "sides": [
            {
                "id": str(side_a.pk),
                "name": "Dawa",
                "sold_here": True,
                "quantity": "1.400",
                "lots": [
                    {"lot_number": "IVM-014", "expiry_date": "2027-01-18", "quantity": "0.400"},
                    {"lot_number": "IVM-021", "expiry_date": "2028-01-28", "quantity": "1.000"},
                ],
            }
        ],
    }


def test_lots_stand_soonest_first_with_an_unknown_date_last(side_a: Side, asha: StaffMember) -> None:
    # A lot sold out is left out; one below zero stays, or the lots would not add up to the side's number.
    item = product("Albendazole", side_a, unit="L", lots=True)
    gone = dt.date(2025, 5, 1)
    moves(item, side_a, "2", lot="HAIJULIKANI", ends=None)
    moves(item, side_a, "5", lot="B", ends=LATER)
    moves(item, side_a, "3", lot="A", ends=LATER)
    moves(item, side_a, "4", lot="ZAMANI", ends=gone)
    sold(item, side_a, "1.5", lot="PUNGUFU", ends=SOON)
    moves(item, side_a, "6", lot="IMEISHA", ends=SOON)
    sold(item, side_a, "6", lot="IMEISHA", ends=SOON)

    answer = one(asha, item)

    assert lots(answer) == [
        ("ZAMANI", "2025-05-01", "4.000"),
        ("PUNGUFU", "2027-01-18", "-1.500"),
        ("A", "2028-01-28", "3.000"),
        ("B", "2028-01-28", "5.000"),
        ("HAIJULIKANI", None, "2.000"),
    ]
    assert answer["quantity"] == answer["sides"][0]["quantity"] == "12.500"


def test_a_product_of_two_sides_says_each_and_the_total(
    side_a: Side, foods: Side, asha: StaffMember, baba: StaffMember
) -> None:
    salt = product("Chumvi ya madini", foods, side_a)
    moves(salt, foods, "41")
    moves(salt, side_a, "36")

    whole = one(baba, salt)
    # In their letters' order, D before F, as Bidhaa names them. No lots: this product tracks none.
    assert [(side["name"], side["quantity"], side["lots"]) for side in whole["sides"]] == [
        ("Dawa", "36.000", []),
        ("Vyakula", "41.000", []),
    ]
    assert whole["quantity"] == "77.000"
    # Asha's own side alone, and a total that is hers: 77 less her 36 would tell her what Vyakula holds.
    hers = one(asha, salt)
    assert [side["name"] for side in hers["sides"]] == ["Dawa"]
    assert hers["quantity"] == "36.000"


def test_each_side_has_its_own_lots(side_a: Side, foods: Side, baba: StaffMember) -> None:
    item = product("Chanjo", side_a, foods, lots=True)
    moves(item, side_a, "3", lot="CH-1", ends=SOON)
    moves(item, foods, "7", lot="CH-1", ends=SOON)
    moves(item, foods, "2", lot="CH-2", ends=LATER)

    assert [[(lot["lot_number"], lot["quantity"]) for lot in side["lots"]] for side in one(baba, item)["sides"]] == [
        [("CH-1", "3.000")],
        [("CH-1", "7.000"), ("CH-2", "2.000")],
    ]


def test_goods_no_longer_sold_say_so_and_whether_bidhaa_has_their_page(
    shop_a: Shop, side_a: Side, foods: Side, asha: StaffMember, baba: StaffMember
) -> None:
    # Stopped by the whole shop: Bidhaa still opens its page, under Zisizouzwa tena. Taken off Dawa alone: Baba's
    # Bidhaa has it, for Vyakula, and Asha's no longer does, so her page shows no link that would answer "not found".
    stopped = product("Cypermethrin", side_a)
    moved = product("Chumvi", side_a, foods)
    moves(stopped, side_a, "18")
    moves(moved, side_a, "4")
    with shop_context(shop_a):
        archive_product(stopped, version=stopped.version, reason="Haiji tena", by=None)
        row = ProductSide.objects.get(product=moved, side=side_a)
        change_product_side(
            row,
            version=row.version,
            sold_here=False,
            shelf_label=row.shelf_label,
            reorder_level=row.reorder_level,
            reorder_qty=row.reorder_qty,
            by=None,
        )

    def seen(staff: StaffMember, item: Product) -> tuple[list[tuple[str, bool]], bool]:
        answer = one(staff, item)
        # What the link promises is what Bidhaa does.
        page = client_for(staff).get(f"/api/v1/catalog/products/{item.pk}/")
        assert answer["on_bidhaa"] is (page.status_code == 200)
        return [(side["name"], side["sold_here"]) for side in answer["sides"]], answer["on_bidhaa"]

    assert seen(asha, stopped) == ([("Dawa", False)], True)
    assert seen(baba, moved) == ([("Dawa", False), ("Vyakula", True)], True)
    assert seen(asha, moved) == ([("Dawa", False)], False)


def test_a_product_the_person_does_not_see_is_not_found(
    side_a: Side, foods: Side, side_b: Side, asha: StaffMember
) -> None:
    # Vyakula's, a neighbour shop's and one no shop has: the same words, so none tells that the product is there.
    pumba = product("Pumba", foods)
    moves(pumba, foods, "500")
    neighbours = product("Dawa ya jirani", side_b)
    moves(neighbours, side_b, "9")

    answers = [client_for(asha).get(f"{STOCK}{pk}/") for pk in (pumba.pk, neighbours.pk, uuid.uuid7())]

    assert [response.status_code for response in answers] == [404, 404, 404]
    assert answers[0].json() == answers[1].json() == answers[2].json()


def test_a_suspended_person_finds_no_product(shop_a: Shop, side_a: Side, asha: StaffMember, baba: StaffMember) -> None:
    # One product by its id is a door of its own beside the list, and an address kept in a phone still knows the id.
    amitraz = product("Amitraz", side_a)
    moves(amitraz, side_a, "41")
    assert one(asha, amitraz)["quantity"] == "41.000"
    with shop_context(shop_a):
        suspend(asha, reason="Likizo", by=baba)
    asha.refresh_from_db()

    response = client_for(asha).get(f"{STOCK}{amitraz.pk}/")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


# --- How much it costs


def test_the_list_costs_the_same_queries_for_ten_products_or_a_hundred(side_a: Side, asha: StaffMember) -> None:
    def queries() -> int:
        with CaptureQueriesContext(connection) as asked_of_the_database:
            answer = asked(asha, side_a, size=100)
        assert len(answer["rows"]) == made
        return len(asked_of_the_database)

    made = 0
    counted: list[int] = []
    for upto in (10, 100):
        for number in range(made, upto):
            item = product(f"Bidhaa {number}", side_a, sold_as=[("1", "chupa", "chupa")], lots=True)
            moves(item, side_a, "5", lot="A", ends=SOON)
        made = upto
        counted.append(queries())

    assert counted[0] == counted[1]
