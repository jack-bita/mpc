"""apps/catalog/tests/test_product_routes.py — the products on their office page, Bidhaa (CAT-3, 03 §5.10).

    GET /api/v1/catalog/products/          every active product the person sees, A to Z, 50 at a time
    GET /api/v1/catalog/products/?q=kupe   the ones the search finds (test_product_search.py has its rules)

Each box: the name, the other names, the sides it is sold on that the person sees, and its default unit with today's
retail price, or none. A product has no one side, so it shows to whoever sees a side it is sold on.

And the routes that grew around a product since, each in its part below: its own page (CAT-4); Badilisha, Acha kuuza,
Rudisha and the stopped ones (CAT-9); its vipimo, `units/`, and its sides' rows, `product-sides/` (CAT-11), each
answering with the page.

    shop      sides                    who asks
    MFANO     Dawa (D), Vyakula (F)    Baba, the owner; Asha, a seller on Dawa; Baraka, a seller on Vyakula

    product              sold on          default unit and today's price
    Amitraz 12.5%        Dawa             Chupa, 8,000
    Chumvi ya madini     Dawa, Vyakula    Kipande, 5,000
    Pumba ya mahindi     Vyakula          Mfuko 50 kg, 65,000 (and Kilo, 1,400, not the default)
    Layers mash          Vyakula          no unit yet
    Sabuni ya mbwa       Dawa             Kipande, no price yet

Fake data only: the repo is public (03 §10).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.catalog.api.pagination import ProductPage, StoppedPage
from apps.catalog.models import Price, Product, ProductSide, SellingUnit, SellingUnitStatus, Tag, TagGroup
from apps.catalog.services import (
    StartingSide,
    add_product,
    add_selling_unit,
    add_tag,
    archive_product,
    change_product,
    change_product_side,
    change_selling_unit,
    set_cost,
    set_price,
)
from apps.control.models import AuditAction, AuditEvent
from apps.core.permissions import HeldPermissions, RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import StaffMember, User
from apps.people.permissions import held_permissions
from apps.people.services import add_staff, suspend
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

PRODUCTS = "/api/v1/catalog/products/"
AMITRAZ = "Amitraz 12.5%"
LICK = "Chumvi ya madini"
PUMBA = "Pumba ya mahindi"
LAYERS = "Layers mash"
SOAP = "Sabuni ya mbwa"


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


def product(shop: Shop, name: str, *sides: Side, other_names: Iterable[str] = (), tags: Iterable[Tag] = ()) -> Product:
    with shop_context(shop):
        return add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side) for side in sides],
            other_names=list(other_names),
            tags=list(tags),
            by=None,
        )


def unit(item: Product, name: str, factor: str = "1") -> SellingUnit:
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


def priced(sold_as: SellingUnit, retail: str, *, starts: dt.date | None = None) -> None:
    with shop_context(sold_as.shop_id):
        today = shop_today(Shop.objects.get(pk=sold_as.shop_id))
        set_price(sold_as, price_id=uuid.uuid7(), retail=Decimal(retail), effective_from=starts or today, by=None)


@pytest.fixture
def stock(shop_a: Shop, side_a: Side, foods: Side) -> Shop:
    with shop_context(shop_a):
        kupe = add_tag(shop_a, tag_id=uuid.uuid7(), group=TagGroup.USE, name="Kupe", synonyms=["tick"], by=None)
    priced(unit(product(shop_a, AMITRAZ, side_a, other_names=["dawa ya kuogesha"], tags=[kupe]), "Chupa"), "8000")
    priced(unit(product(shop_a, LICK, side_a, foods, other_names=["mineral lick"]), "Kipande"), "5000")
    pumba = product(shop_a, PUMBA, foods, other_names=["bran"])
    priced(unit(pumba, "Mfuko 50 kg", "50"), "65000")
    priced(unit(pumba, "Kilo"), "1400")
    product(shop_a, LAYERS, foods, other_names=["chakula cha kuku wa mayai"])
    unit(product(shop_a, SOAP, side_a), "Kipande")
    return shop_a


def listed(client: APIClient, **query: str) -> list[dict[str, Any]]:
    answer = client.get(PRODUCTS, query)
    assert answer.status_code == 200, answer.json()
    return list(answer.json()["results"])


def names(client: APIClient, **query: str) -> list[str]:
    return [line["name"] for line in listed(client, **query)]


def box(client: APIClient, name: str) -> dict[str, Any]:
    return next(line for line in listed(client) if line["name"] == name)


# --- What shows, and in what order


def test_the_list_shows_active_products_a_to_z_whatever_the_case(shop_a: Shop, side_a: Side, baba: StaffMember) -> None:
    # The name in small letters decides: "amitraz dip", typed in small letters, comes first, never after every capital.
    # An archived product leaves the list (CAT-4 shows it, with bring-back).
    for name in ("Zinc oxide", "amitraz dip", "Bran mix", "ivermectin"):
        product(shop_a, name, side_a)
    gone = product(shop_a, "Albendazole", side_a)
    with shop_context(shop_a):
        archive_product(gone, version=gone.version, reason="Haiuzwi tena", by=None)

    assert names(client_for(baba)) == ["amitraz dip", "Bran mix", "ivermectin", "Zinc oxide"]


def test_a_box_holds_the_products_words(stock: Shop, baba: StaffMember) -> None:
    line = box(client_for(baba), PUMBA)
    assert {key: line[key] for key in ("name", "other_names", "sides")} == {
        "name": PUMBA,
        "other_names": ["bran"],
        "sides": ["Vyakula"],
    }


def test_the_list_keeps_to_the_sides_a_person_sees(
    stock: Shop, baba: StaffMember, asha: StaffMember, baraka: StaffMember
) -> None:
    # Asha sells on Dawa alone: Vyakula's pumba and layers mash never show to her, nor Dawa's to Baraka.
    assert names(client_for(asha)) == [AMITRAZ, LICK, SOAP]
    assert names(client_for(baraka)) == [LICK, LAYERS, PUMBA]
    assert names(client_for(baba)) == [AMITRAZ, LICK, LAYERS, PUMBA, SOAP]


def test_a_product_on_both_sides_shows_to_both(stock: Shop, asha: StaffMember, baraka: StaffMember) -> None:
    assert LICK in names(client_for(asha))
    assert LICK in names(client_for(baraka))


def test_a_box_names_only_the_sides_the_person_sees(
    stock: Shop, baba: StaffMember, asha: StaffMember, baraka: StaffMember
) -> None:
    # The lick is sold on both; Asha's box says Dawa alone, as a side she doesn't see isn't shown to exist (PPL-5).
    assert box(client_for(baba), LICK)["sides"] == ["Dawa", "Vyakula"]
    assert box(client_for(asha), LICK)["sides"] == ["Dawa"]
    assert box(client_for(baraka), LICK)["sides"] == ["Vyakula"]


def test_a_product_taken_off_a_side_leaves_that_sides_list(
    stock: Shop, foods: Side, baba: StaffMember, baraka: StaffMember
) -> None:
    # The lick taken off Vyakula: its row stays, sold_here off (rule 7), and Baraka sees it no more.
    with shop_context(stock):
        row = ProductSide.objects.get(product__name=LICK, side=foods)
        change_product_side(
            row,
            version=row.version,
            sold_here=False,
            shelf_label=row.shelf_label,
            reorder_level=row.reorder_level,
            reorder_qty=row.reorder_qty,
            by=None,
        )
    assert LICK not in names(client_for(baraka))
    assert box(client_for(baba), LICK)["sides"] == ["Dawa"]


# --- The price on a box


def test_a_box_shows_todays_price_of_the_default_unit(stock: Shop, baba: StaffMember) -> None:
    # Pumba's default unit is its first, the bag; the kilo's 1,400 is never the box's. Money as a string (ADR-0024).
    line = box(client_for(baba), PUMBA)
    assert (line["unit"], line["retail"]) == ("Mfuko 50 kg", "65000.00")


def test_a_price_from_a_day_to_come_waits_and_a_same_day_fix_wins(stock: Shop, baba: StaffMember) -> None:
    with shop_context(stock):
        bag = SellingUnit.objects.get(name="Mfuko 50 kg")
    today = shop_today(stock)
    priced(bag, "70000", starts=today + dt.timedelta(days=1))
    assert box(client_for(baba), PUMBA)["retail"] == "65000.00"
    # A typo fixed this morning: the row written last for today counts, as price_on reads (CAT-2).
    priced(bag, "64000")
    assert box(client_for(baba), PUMBA)["retail"] == "64000.00"


def test_no_unit_or_no_price_yet_is_null(stock: Shop, baba: StaffMember) -> None:
    client = client_for(baba)
    assert (box(client, LAYERS)["unit"], box(client, LAYERS)["retail"]) == (None, None)
    assert (box(client, SOAP)["unit"], box(client, SOAP)["retail"]) == ("Kipande", None)


def test_buying_prices_never_show(stock: Shop, baba: StaffMember) -> None:
    # The owner holds cost.view, and still the list carries no buying price: it is CAT-5's, behind its own key.
    with shop_context(stock):
        pumba = Product.objects.get(name=PUMBA)
        set_cost(pumba, cost_id=uuid.uuid7(), cost=Decimal("1137"), effective_from=shop_today(stock), by=None)
    answer = client_for(baba).get(PRODUCTS)
    assert "1137" not in answer.content.decode()
    # The photo is its id alone (CAT-8): never a buying price beside it.
    assert set(answer.json()["results"][0]) == {"id", "name", "other_names", "sides", "unit", "retail", "photo"}


# --- Who sees nothing


def test_a_suspended_person_sees_no_products(stock: Shop, asha: StaffMember) -> None:
    with shop_context(stock):
        suspend(asha, by=None, reason="Hakuja kazini siku 3")
    # Suspended, she holds no key, so sees no side, and no product: an empty list, as for anyone who sees no side.
    assert client_for(asha).get(PRODUCTS).json()["results"] == []


# --- The search, through the route


def test_the_search_finds_through_the_route(stock: Shop, baba: StaffMember, asha: StaffMember) -> None:
    client = client_for(baba)
    assert names(client, q="bran") == [PUMBA]
    assert names(client, q="tick") == [AMITRAZ]
    assert client.get(PRODUCTS, {"q": "bran"}).json()["close"] is False
    # The search keeps to the person's sides too: "bran" is Vyakula's pumba, which Asha never sees, and comes close to
    # nothing on Dawa.
    assert names(client_for(asha), q="bran") == []


def test_another_shops_search_never_finds_this_shops_products(
    stock: Shop, shop_b: Shop, side_b: Side, staff_b: StaffMember, give_role: GiveRole
) -> None:
    # The owner of another shop, with a product of his own, searches for MFANO's: by its name, by its tag's synonym, and
    # by a near miss the close pass would catch. The search narrows only his own shop's rows, through the guard (T1),
    # so none of MFANO's comes back, nor any word of it; his own does. The tenancy sweep calls the list with no search.
    give_role(staff_b, RoleTemplate.OWNER, None)
    product(shop_b, "Mbolea ya Jirani", side_b)
    client = client_for(staff_b)
    for typed in ("amitraz", "tick", "amitrz", "pumba", "pmba"):
        answer = client.get(PRODUCTS, {"q": typed})
        assert answer.json()["results"] == [], typed
        assert AMITRAZ not in answer.content.decode()
        assert PUMBA not in answer.content.decode()
    assert names(client, q="mbolea") == ["Mbolea ya Jirani"]


def test_close_matches_are_said(stock: Shop, baba: StaffMember) -> None:
    answer = client_for(baba).get(PRODUCTS, {"q": "pmba"}).json()
    assert ([line["name"] for line in answer["results"]], answer["close"]) == ([PUMBA], True)


def test_a_search_too_long_is_refused(stock: Shop, baba: StaffMember) -> None:
    refused = client_for(baba).get(PRODUCTS, {"q": "p" * 101})
    assert (refused.status_code, refused.json()["fields"]) == (400, {"q": ["max_length"]})
    assert client_for(baba).get(PRODUCTS, {"q": "p" * 100}).status_code == 200


# --- Pages and their cost


def test_a_long_list_comes_in_pages(
    shop_a: Shop, side_a: Side, baba: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 50 a page; 2 here, so three products make two pages, A to Z across both.
    monkeypatch.setattr(ProductPage, "page_size", 2)
    for name in ("Chumvi", "amitraz", "Bran"):
        product(shop_a, name, side_a)
    client = client_for(baba)
    first = client.get(PRODUCTS).json()
    second = client.get(first["next"]).json()

    assert [line["name"] for line in first["results"]] == ["amitraz", "Bran"]
    assert [line["name"] for line in second["results"]] == ["Chumvi"]
    assert second["next"] is None


def test_the_list_costs_the_same_queries_for_many(shop_a: Shop, side_a: Side, foods: Side, baba: StaffMember) -> None:
    # Three queries for a page's sides, units and prices, never one per box.
    def queries() -> int:
        with CaptureQueriesContext(connection) as asked:
            assert client_for(baba).get(PRODUCTS).status_code == 200
        return len(asked)

    priced(unit(product(shop_a, "Bidhaa 0", side_a, foods), "Kipande"), "1000")
    for_one = queries()
    for number in range(1, 11):
        priced(unit(product(shop_a, f"Bidhaa {number}", side_a, foods), "Kipande"), "1000")

    assert queries() == for_one


# --- A product's own page (CAT-4): GET /api/v1/catalog/products/{id}/


def page(client: APIClient, name: str, *, shop: Shop) -> Any:
    # The page of the product named, asked by its id, as a tap on its box asks.
    with shop_context(shop):
        product_id = Product.objects.get(name=name).pk
    return client.get(f"{PRODUCTS}{product_id}/")


def test_a_products_page_holds_what_the_page_shows(stock: Shop, baba: StaffMember) -> None:
    # Pumba as its page shows it: its words, its side, its tags, and each kipimo with today's prices, the default first.
    # Its version, which CAT-9's Badilisha sends back. Money and sizes as strings (ADR-0024).
    with shop_context(stock):
        ngombe = add_tag(stock, tag_id=uuid.uuid7(), group=TagGroup.ANIMAL, name="Ng'ombe", by=None)
        pumba = Product.objects.get(name=PUMBA)
        bag = SellingUnit.objects.get(name="Mfuko 50 kg")
        change_product(
            pumba,
            version=pumba.version,
            name=PUMBA,
            other_names=["bran"],
            base_unit="kg",
            barcodes=[],
            tracks_batches=False,
            prescription_only=False,
            tags=[ngombe],
            by=None,
        )
        set_price(
            bag,
            price_id=uuid.uuid7(),
            retail=Decimal(65000),
            jumla=Decimal(62000),
            floor=Decimal(60000),
            effective_from=shop_today(stock),
            by=None,
        )
        pumba.refresh_from_db()

    answer = page(client_for(baba), PUMBA, shop=stock)

    assert answer.status_code == 200, answer.json()
    found = answer.json()
    lists = {"sides", "tags", "units", "stopped_units", "side_rows", "sides_to_put_on"}
    assert {key: found[key] for key in found if key not in lists} == {
        "id": str(pumba.pk),
        "version": pumba.version,
        "name": PUMBA,
        "other_names": ["bran"],
        "base_unit": "kg",
        "tracks_batches": False,
        "prescription_only": False,
        "status": "active",
        "may_change": True,
        "may_add_unit": True,
        "base_unit_fixed": True,
        "stopped_at": None,
        "stopped_reason": None,
        # CAT-8: no photo yet.
        "photo": None,
        # CAT-5: the owner may change its prices and its buying price, and sees the card, with no buying price yet.
        "may_change_prices": True,
        "buying": {"today": None, "coming": []},
        "may_set_cost": True,
    }
    assert [side["name"] for side in found["sides"]] == ["Vyakula"]
    assert found["tags"] == [{"id": str(ngombe.pk), "group": "animal", "name": "Ng'ombe"}]
    assert [
        (unit["name"], unit["factor"], unit["is_default"], unit["retail"], unit["jumla"], unit["floor"])
        for unit in found["units"]
    ] == [
        ("Mfuko 50 kg", "50.000", True, "65000.00", "62000.00", "60000.00"),
        ("Kilo", "1.000", False, "1400.00", None, None),
    ]
    assert set(found["units"][0]) == {
        "id",
        "version",
        "name",
        "word_one",
        "word_many",
        "factor",
        "is_weighed",
        "is_default",
        "retail",
        "jumla",
        "floor",
        "coming",
    }


def test_a_page_holds_each_kipimos_version_and_the_stopped_ones(stock: Shop, baba: StaffMember) -> None:
    # CAT-11: a kipimo's Sheet sends the version it opened on (02 §1), and a stopped kipimo shows under Vilivyoachwa,
    # so its Sheet can bring it back. The kilo stopped is version 2; it leaves the units, the counter's list.
    with shop_context(stock):
        kilo = SellingUnit.objects.get(name="Kilo")
        change_selling_unit(
            kilo,
            version=kilo.version,
            name=kilo.name,
            word_one=kilo.word_one,
            word_many=kilo.word_many,
            is_weighed=kilo.is_weighed,
            barcode=kilo.barcode,
            status=SellingUnitStatus.ARCHIVED,
            by=None,
        )

    found = page(client_for(baba), PUMBA, shop=stock).json()

    assert [(unit["name"], unit["version"]) for unit in found["units"]] == [("Mfuko 50 kg", 1)]
    assert [(unit["name"], unit["version"], unit["retail"]) for unit in found["stopped_units"]] == [
        ("Kilo", 2, "1400.00")
    ]


def test_a_page_holds_each_side_row_a_person_sees(
    stock: Shop, side_a: Side, foods: Side, baba: StaffMember, writer: StaffMember, baraka: StaffMember
) -> None:
    # CAT-11: each side's row, its shelf and reorder level, switched off too (haiuzwi hapa), so a side's Sheet opens on
    # it, and whether this person may change that row: product.manage on that side alone. The lick's Dawa row is
    # switched off; the Vyakula writer and seller see only Vyakula's, as a side someone doesn't see isn't shown.
    with shop_context(stock):
        lick = Product.objects.get(name=LICK)
        dawa = ProductSide.objects.get(product=lick, side=side_a)
        vyakula = ProductSide.objects.get(product=lick, side=foods)
        change_product_side(
            vyakula,
            version=vyakula.version,
            sold_here=True,
            shelf_label="Rafu 2",
            reorder_level=Decimal("5"),
            reorder_qty=Decimal("20"),
            by=None,
        )
        change_product_side(
            dawa, version=dawa.version, sold_here=False, shelf_label="", reorder_level=None, reorder_qty=None, by=None
        )

    def rows(staff: StaffMember) -> list[tuple[Any, ...]]:
        found = page(client_for(staff), LICK, shop=stock).json()
        return [
            (
                row["side_name"],
                row["version"],
                row["sold_here"],
                row["shelf_label"],
                row["reorder_level"],
                row["reorder_qty"],
                row["may_change"],
            )
            for row in found["side_rows"]
        ]

    assert rows(baba) == [
        ("Dawa", 2, False, "", None, None, True),
        ("Vyakula", 2, True, "Rafu 2", "5.000", "20.000", True),
    ]
    assert rows(writer) == [("Vyakula", 2, True, "Rafu 2", "5.000", "20.000", True)]
    assert rows(baraka) == [("Vyakula", 2, True, "Rafu 2", "5.000", "20.000", False)]
    with shop_context(stock):
        assert page(client_for(baba), LICK, shop=stock).json()["side_rows"][1]["id"] == str(vyakula.pk)


def test_a_page_says_who_may_add_a_kipimo(
    stock: Shop, baba: StaffMember, writer: StaffMember, asha: StaffMember
) -> None:
    # CAT-11: + Ongeza kipimo types a price, so it shows to whoever holds product.manage and price.change on every side
    # the product is sold on: the writer on Vyakula for Pumba, not for the lick Dawa sells too; never a seller.
    assert page(client_for(baba), LICK, shop=stock).json()["may_add_unit"] is True
    assert page(client_for(writer), PUMBA, shop=stock).json()["may_add_unit"] is True
    assert page(client_for(writer), LICK, shop=stock).json()["may_add_unit"] is False
    assert page(client_for(asha), AMITRAZ, shop=stock).json()["may_add_unit"] is False


def test_a_page_reads_the_persons_keys_once(stock: Shop, writer: StaffMember, monkeypatch: pytest.MonkeyPatch) -> None:
    # Each side row's may_change, may_change and may_add_unit all come from one read of the person's keys (CAT-11's
    # review): the page answers every Sheet's change too, so a read per question would add up. The rule itself is
    # still the one the services ask (may_on_every_side), handed the keys already read.
    reads: list[StaffMember] = []

    def counted(staff: StaffMember) -> HeldPermissions:
        reads.append(staff)
        return held_permissions(staff)

    monkeypatch.setattr("apps.catalog.selectors.held_permissions", counted)
    monkeypatch.setattr("apps.catalog.permissions.held_permissions", counted)

    answer = page(client_for(writer), LICK, shop=stock).json()

    assert (answer["may_change"], answer["may_add_unit"]) == (False, False)
    assert len(reads) == 1


def test_a_page_offers_the_sides_to_put_it_on(
    stock: Shop, side_a: Side, foods: Side, baba: StaffMember, writer: StaffMember, baraka: StaffMember
) -> None:
    # CAT-11: + Weka upande offers the sides the product has no row on, where the person holds product.manage: Pumba,
    # on Vyakula, can go on Dawa for the owner; the Vyakula writer and seller have nowhere to put it. A side switched
    # off is no offer: its row is on the page, and its own Sheet switches it on again.
    def offered(staff: StaffMember, name: str) -> list[str]:
        return [side["name"] for side in page(client_for(staff), name, shop=stock).json()["sides_to_put_on"]]

    assert offered(baba, PUMBA) == ["Dawa"]
    assert offered(writer, PUMBA) == []
    assert offered(baraka, PUMBA) == []
    with shop_context(stock):
        lick = Product.objects.get(name=LICK)
        dawa = ProductSide.objects.get(product=lick, side=side_a)
        change_product_side(
            dawa, version=dawa.version, sold_here=False, shelf_label="", reorder_level=None, reorder_qty=None, by=None
        )
    assert offered(baba, LICK) == []


def test_a_page_keeps_to_the_sides_a_person_sees(stock: Shop, asha: StaffMember, baraka: StaffMember) -> None:
    # A Dawa-only product is not found for a Vyakula seller, as if it were not there (03 §5.4), and a Vyakula one for a
    # Dawa seller; the lick both sides sell is found by both, naming only the side each sees (PPL-5).
    assert page(client_for(baraka), AMITRAZ, shop=stock).status_code == 404
    assert page(client_for(asha), PUMBA, shop=stock).status_code == 404
    assert [side["name"] for side in page(client_for(asha), LICK, shop=stock).json()["sides"]] == ["Dawa"]
    assert [side["name"] for side in page(client_for(baraka), LICK, shop=stock).json()["sides"]] == ["Vyakula"]


def test_a_page_shows_active_kipimo_and_todays_prices_only(stock: Shop, side_a: Side, baba: StaffMember) -> None:
    # The kilo archived leaves the page; the bag's price from tomorrow waits for its day; a kipimo with no price yet
    # shows none.
    with shop_context(stock):
        bag = SellingUnit.objects.get(name="Mfuko 50 kg")
        kilo = SellingUnit.objects.get(name="Kilo")
        change_selling_unit(
            kilo,
            version=kilo.version,
            name=kilo.name,
            word_one=kilo.word_one,
            word_many=kilo.word_many,
            is_weighed=kilo.is_weighed,
            barcode=kilo.barcode,
            status=SellingUnitStatus.ARCHIVED,
            by=None,
        )
    priced(bag, "70000", starts=shop_today(stock) + dt.timedelta(days=1))
    unit(product(stock, "Pumba ya ngano", side_a), "Mfuko 25 kg", "25")

    units = page(client_for(baba), PUMBA, shop=stock).json()["units"]
    assert [(unit["name"], unit["retail"]) for unit in units] == [("Mfuko 50 kg", "65000.00")]
    assert page(client_for(baba), "Pumba ya ngano", shop=stock).json()["units"][0]["retail"] is None


def test_a_page_holds_a_buying_price_only_in_buying(stock: Shop, baba: StaffMember) -> None:
    # CAT-4 sent no buying price at all; CAT-5's Bei ya kununua card shows it to the owner, who holds cost.view, and
    # only in `buying`: never beside a kipimo's prices, where a screen showing them to everyone could show it too. Who
    # gets none at all is test_price_routes.py's.
    with shop_context(stock):
        pumba = Product.objects.get(name=PUMBA)
        set_cost(pumba, cost_id=uuid.uuid7(), cost=Decimal("1137"), effective_from=shop_today(stock), by=None)
    found = page(client_for(baba), PUMBA, shop=stock).json()
    assert found["buying"]["today"]["cost"] == "1137.00"
    assert "1137" not in str({key: value for key, value in found.items() if key != "buying"})


def test_a_suspended_person_finds_no_page(stock: Shop, asha: StaffMember) -> None:
    with shop_context(stock):
        suspend(asha, by=None, reason="Hakuja kazini siku 3")
    assert page(client_for(asha), AMITRAZ, shop=stock).status_code == 404


def test_another_shops_product_is_not_found(stock: Shop, staff_b: StaffMember, give_role: GiveRole) -> None:
    # Shop B's owner, asking for shop A's Pumba by its id: not found, as an id no shop has (03 §5.4).
    give_role(staff_b, RoleTemplate.OWNER, None)
    assert page(client_for(staff_b), PUMBA, shop=stock).status_code == 404


def test_a_page_costs_the_same_queries_for_many_kipimo(
    shop_a: Shop, side_a: Side, foods: Side, baba: StaffMember
) -> None:
    # A few queries for the product, its sides, its tags, its units and their prices, never one per kipimo.
    item = product(shop_a, "Chumvi", side_a, foods)
    priced(unit(item, "Kipimo 0"), "1000")

    def queries() -> int:
        with CaptureQueriesContext(connection) as asked:
            assert client_for(baba).get(f"{PRODUCTS}{item.pk}/").status_code == 200
        return len(asked)

    for_one = queries()
    for number in range(1, 6):
        priced(unit(item, f"Kipimo {number}", str(number + 1)), "1000")

    assert queries() == for_one


# --- Adding a product (CAT-4): POST /api/v1/catalog/products/, Bidhaa mpya's one Hifadhi


@pytest.fixture
def writer(shop_a: Shop, foods: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone: products and prices there, as PPL-3's template gives them.
    user = User.objects.create_user(full_name="Neema Mfano")
    with shop_context(shop_a):
        staff = add_staff(shop=shop_a, user=user, display_name="Neema", by=None)
    give_role(staff, RoleTemplate.ORDER_WRITER, foods)
    return staff


def new_pumba(*sides: Side, name: str = "Pumba ya ngano", tags: Iterable[Tag] = ()) -> dict[str, Any]:
    # The form as Bidhaa mpya sends it, every id made by the app (ADR-0007): money and sizes as strings (ADR-0024).
    return {
        "id": str(uuid.uuid7()),
        "name": name,
        "other_names": ["wheat bran"],
        "base_unit": "kg",
        "sides": [str(side.pk) for side in sides],
        "tags": [str(tag.pk) for tag in tags],
        "tracks_batches": False,
        "prescription_only": False,
        "units": [
            {
                "id": str(uuid.uuid7()),
                "price_id": str(uuid.uuid7()),
                "name": "Mfuko 50 kg",
                "word_one": "mfuko",
                "word_many": "mifuko",
                "factor": "50",
                "is_weighed": False,
                "retail": "60000",
                "jumla": "58000",
                "floor": None,
            },
            {
                "id": str(uuid.uuid7()),
                "price_id": str(uuid.uuid7()),
                "name": "Kilo",
                "word_one": "kilo",
                "word_many": "kilo",
                "factor": "1",
                "is_weighed": True,
                "retail": "1300",
            },
        ],
    }


def test_meneja_adds_a_product_and_gets_its_page(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # 201, and the product as its page shows it, so the form lands where a tap on its box would.
    sent = new_pumba(foods)
    answer = client_for(baba).post(PRODUCTS, sent, format="json")

    assert answer.status_code == 201, answer.json()
    found = answer.json()
    assert (found["id"], found["name"], found["other_names"]) == (sent["id"], "Pumba ya ngano", ["wheat bran"])
    assert [side["name"] for side in found["sides"]] == ["Vyakula"]
    assert [(unit["name"], unit["is_default"], unit["retail"], unit["jumla"]) for unit in found["units"]] == [
        ("Mfuko 50 kg", True, "60000.00", "58000.00"),
        ("Kilo", False, "1300.00", None),
    ]
    assert found == page(client_for(baba), "Pumba ya ngano", shop=stock).json()


def test_a_form_sent_twice_makes_one_product(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # The answer was lost on a slow line, and the phone sends the same form again: the same product comes back, never a
    # second Pumba (ADR-0007).
    sent = new_pumba(foods)
    first = client_for(baba).post(PRODUCTS, sent, format="json")
    again = client_for(baba).post(PRODUCTS, sent, format="json")

    assert (first.status_code, again.status_code) == (201, 201)
    assert first.json() == again.json()
    with shop_context(stock):
        assert Product.objects.filter(name="Pumba ya ngano").count() == 1
        assert SellingUnit.objects.filter(product_id=sent["id"]).count() == 2


def test_an_order_writer_on_foods_adds_only_a_foods_product(
    stock: Shop, side_a: Side, foods: Side, writer: StaffMember, give_role: GiveRole
) -> None:
    # The key on the sides a product starts on, not on the whole shop (02 §6; Jack, CAT-1: B): the base alone would ask
    # it on the whole shop, which the writer doesn't hold, and refuse even a Vyakula product. A Seller on Dawa too, so
    # Dawa is a side the writer sees, and a Dawa product is refused for the key, not "not found" (the test below).
    give_role(writer, RoleTemplate.SELLER, side_a)
    client = client_for(writer)
    assert client.post(PRODUCTS, new_pumba(foods), format="json").status_code == 201

    for sides in ((side_a,), (side_a, foods)):
        refused = client.post(PRODUCTS, new_pumba(*sides, name="Mashudu"), format="json")
        assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    with shop_context(stock):
        assert not Product.objects.filter(name="Mashudu").exists()


def test_a_seller_adds_no_product(stock: Shop, side_a: Side, asha: StaffMember) -> None:
    # A Seller holds neither product.manage nor price.change anywhere: a whole form is refused for the key, and nothing
    # is saved.
    refused = client_for(asha).post(PRODUCTS, new_pumba(side_a), format="json")
    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    with shop_context(stock):
        assert not Product.objects.filter(name="Pumba ya ngano").exists()


def test_a_form_of_the_wrong_shape_is_answered_before_the_key(stock: Shop, side_a: Side, asha: StaffMember) -> None:
    # The order the view's comment says (check_side_permission): the form's shape first, as the base reads it to find
    # the new row's side, then the key. A Seller who sends no retail hears of the box, which tells them nothing of the
    # shop: a field missing is the same for everyone.
    sent = new_pumba(side_a)
    del sent["units"][0]["retail"]
    refused = client_for(asha).post(PRODUCTS, sent, format="json")
    assert refused.status_code == 400
    assert refused.json()["fields"] == {"units.0.retail": ["required"]}


def test_a_kipimos_mistake_comes_beside_its_box(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # The kilo's size typed 0, and the bag's jumla above its retail: each beside its own box, by its place in the list,
    # counted from 0, as the form numbers them; nothing saved.
    sent = new_pumba(foods)
    sent["units"][0]["jumla"] = "61000"
    sent["units"][1]["factor"] = "0"
    refused = client_for(baba).post(PRODUCTS, sent, format="json")

    assert refused.status_code == 400
    assert refused.json()["fields"] == {
        "units.0.jumla": ["price.jumla_above_retail"],
        "units.1.factor": ["selling_unit.factor_invalid"],
    }
    with shop_context(stock):
        assert not Product.objects.filter(name="Pumba ya ngano").exists()


def test_the_products_own_mistakes_come_with_the_services_codes(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # A blank name, a name taken and no kipimo say the catalog's own words, never DRF's general "blank".
    client = client_for(baba)
    blank = new_pumba(foods, name="  ")
    taken = new_pumba(foods, name=PUMBA.upper())
    no_kipimo = {**new_pumba(foods), "units": []}

    assert client.post(PRODUCTS, blank, format="json").json()["fields"] == {"name": ["product.name_blank"]}
    assert client.post(PRODUCTS, taken, format="json").json()["fields"] == {"name": ["product.name_taken"]}
    assert client.post(PRODUCTS, no_kipimo, format="json").json()["fields"] == {"units": ["product.unit_required"]}


def test_a_side_or_tag_of_another_shop_is_not_found(stock: Shop, foods: Side, baba: StaffMember, shop_b: Shop) -> None:
    # Shop B's side and tag, sent by their ids: "not found" beside each box, as an id no shop has (03 §5.4).
    with shop_context(shop_b):
        their_side = add_side(shop=shop_b, code="D", name="Dawa", by=None)
        their_tag = add_tag(shop_b, tag_id=uuid.uuid7(), group=TagGroup.USE, name="Kupe", by=None)
    refused = client_for(baba).post(PRODUCTS, new_pumba(their_side, tags=[their_tag]), format="json")

    assert refused.status_code == 400
    assert refused.json()["fields"] == {"sides.0": ["does_not_exist"], "tags.0": ["does_not_exist"]}


def test_a_kipimo_or_price_id_another_shop_holds_is_taken_beside_its_place(
    stock: Shop, foods: Side, baba: StaffMember, shop_b: Shop, side_b: Side
) -> None:
    # Shop B's kipimo and price, their ids sent again for this shop's new ones. Only the insert finds them, as the
    # guard hides every other shop's row: answered id.taken beside each kipimo's place, nothing more about whose they
    # are (03 §5.4), never a server error, and nothing saved (CAT-4's review).
    theirs = unit(product(shop_b, "Mbolea ya Jirani", side_b), "Mfuko")
    their_price = uuid.uuid7()
    with shop_context(shop_b):
        set_price(theirs, price_id=their_price, retail=Decimal("1000"), effective_from=shop_today(shop_b), by=None)
    sent = new_pumba(foods)
    sent["units"][0]["id"] = str(theirs.id)
    sent["units"][1]["price_id"] = str(their_price)

    refused = client_for(baba).post(PRODUCTS, sent, format="json")

    assert refused.status_code == 400
    assert refused.json()["fields"] == {"units.0.id": ["id.taken"], "units.1.price_id": ["id.taken"]}
    with shop_context(stock):
        assert not Product.objects.filter(name="Pumba ya ngano").exists()


def test_a_kipimo_id_this_shop_holds_is_taken_too(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # This shop's own kipimo, whose id full_clean finds before the insert: the same answer as another shop's, id.taken
    # beside its place, so the two can't be told apart (03 §5.4).
    with shop_context(stock):
        ours = SellingUnit.objects.filter(name="Mfuko 50 kg").get()
    sent = new_pumba(foods)
    sent["units"][1]["id"] = str(ours.id)

    refused = client_for(baba).post(PRODUCTS, sent, format="json")

    assert refused.status_code == 400
    assert refused.json()["fields"] == {"units.1.id": ["id.taken"]}


def test_a_side_the_person_doesnt_see_is_not_found(stock: Shop, side_a: Side, writer: StaffMember) -> None:
    # The Vyakula writer sends Dawa's id: Dawa is hidden from the writer, so it is "not found", as if it were not there
    # (PPL-5), never "you may not" about a side the writer isn't shown.
    refused = client_for(writer).post(PRODUCTS, new_pumba(side_a), format="json")
    assert refused.json()["fields"] == {"sides.0": ["does_not_exist"]}


# --- Badilisha: a product changed through the route, by its version (CAT-9)
#
#     PATCH /api/v1/catalog/products/{id}/   its words, its tags, batches and prescription, with the version it read
#
# Barcodes are not sent: scanning is Later, so the form leaves them as they are. Sides and kipimo are CAT-11's.


def changed_pumba(client: APIClient, shop: Shop, of: str = PUMBA, **fields: Any) -> dict[str, Any]:
    # Badilisha's form as it is sent: every field the form holds, filled from the product's page, then `fields` on top.
    found = page(client, of, shop=shop).json()
    return {
        "version": found["version"],
        "name": found["name"],
        "other_names": found["other_names"],
        "base_unit": found["base_unit"],
        "tags": [tag["id"] for tag in found["tags"]],
        "tracks_batches": found["tracks_batches"],
        "prescription_only": found["prescription_only"],
        **fields,
    }


def patch(client: APIClient, shop: Shop, name: str, form: dict[str, Any]) -> Any:
    with shop_context(shop):
        product_id = Product.objects.get(name=name).pk
    return client.patch(f"{PRODUCTS}{product_id}/", form, format="json")


def test_meneja_changes_a_product_and_gets_its_page(stock: Shop, baba: StaffMember) -> None:
    # Pumba renamed and tagged Kuku, as in the card: the answer is its page, at its next version.
    with shop_context(stock):
        kuku = add_tag(stock, tag_id=uuid.uuid7(), group=TagGroup.ANIMAL, name="Kuku", by=None)
    client = client_for(baba)
    form = changed_pumba(client, stock, of=PUMBA)
    form |= {"name": "Pumba ya mahindi nyeupe", "other_names": ["bran", "pumba nyeupe"], "tags": [str(kuku.pk)]}

    answer = patch(client, stock, PUMBA, form)

    assert answer.status_code == 200, answer.json()
    found = answer.json()
    assert (found["name"], found["other_names"], found["version"]) == (
        "Pumba ya mahindi nyeupe",
        ["bran", "pumba nyeupe"],
        form["version"] + 1,
    )
    assert [tag["name"] for tag in found["tags"]] == ["Kuku"]
    assert [unit["name"] for unit in found["units"]] == ["Mfuko 50 kg", "Kilo"]


def test_a_stale_version_is_refused_never_lost(stock: Shop, baba: StaffMember) -> None:
    # Two people open Badilisha on Pumba; the first saves. The second's copy is old: refused, 409, so it never undoes
    # the first's change (02 §1). Its screen offers the page again.
    client = client_for(baba)
    first = changed_pumba(client, stock, of=PUMBA)
    second = dict(first)
    assert patch(client, stock, PUMBA, first | {"other_names": ["bran", "pumba"]}).status_code == 200

    refused = patch(client, stock, PUMBA, second | {"prescription_only": True})

    assert (refused.status_code, refused.json()["code"]) == (409, "version_conflict")
    assert page(client, PUMBA, shop=stock).json()["other_names"] == ["bran", "pumba"]


def test_an_order_writer_on_foods_changes_only_a_foods_product(
    stock: Shop, writer: StaffMember, baba: StaffMember
) -> None:
    # Jack, CAT-1: B. Pumba is Vyakula's alone, the writer's to change; the lick is on Dawa too, whose counter a rename
    # reaches, so it is refused; Amitraz is Dawa's alone, a side the writer doesn't see: not found.
    client = client_for(writer)
    owner = client_for(baba)

    assert (
        patch(client, stock, PUMBA, changed_pumba(client, stock, of=PUMBA, prescription_only=True)).status_code == 200
    )
    refused = patch(client, stock, LICK, changed_pumba(owner, stock, of=LICK, prescription_only=True))
    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    hidden = patch(client, stock, AMITRAZ, changed_pumba(owner, stock, of=AMITRAZ, prescription_only=True))
    assert hidden.status_code == 404


def test_a_seller_changes_no_product(stock: Shop, asha: StaffMember, baba: StaffMember) -> None:
    # A seller sees Amitraz on Dawa, and holds no product.manage anywhere: refused, and Amitraz is as it was.
    form = changed_pumba(client_for(baba), stock, of=AMITRAZ)
    refused = patch(client_for(asha), stock, AMITRAZ, form | {"name": "xxx"})

    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    assert page(client_for(baba), AMITRAZ, shop=stock).json()["name"] == AMITRAZ


def test_a_page_says_who_may_change_it(stock: Shop, baba: StaffMember, writer: StaffMember, asha: StaffMember) -> None:
    # The screen sees only the sides the person sees, so it can't tell alone whether they hold product.manage on every
    # side the product is on: the lick is on Dawa too, which the Vyakula writer doesn't see. The page says it.
    assert page(client_for(baba), LICK, shop=stock).json()["may_change"] is True
    assert page(client_for(writer), PUMBA, shop=stock).json()["may_change"] is True
    assert page(client_for(writer), LICK, shop=stock).json()["may_change"] is False
    assert page(client_for(asha), AMITRAZ, shop=stock).json()["may_change"] is False


def test_a_page_says_whether_the_base_unit_is_fixed(stock: Shop, baba: StaffMember) -> None:
    # Pumba's bag counts 50 kg: its base unit is kept (product.base_unit_fixed), and Badilisha shows it, not a box.
    # Layers mash has no kipimo yet, so its base unit may still change.
    client = client_for(baba)

    assert page(client, PUMBA, shop=stock).json()["base_unit_fixed"] is True
    assert page(client, LAYERS, shop=stock).json()["base_unit_fixed"] is False


def test_a_changes_mistakes_come_beside_their_boxes(stock: Shop, baba: StaffMember) -> None:
    # The service's own words: a taken name, a blank one, a base unit kept, each beside its box.
    client = client_for(baba)

    def said(**fields: Any) -> Any:
        return patch(client, stock, PUMBA, changed_pumba(client, stock, **fields)).json()["fields"]

    assert said(name=LICK.upper()) == {"name": ["product.name_taken"]}
    assert said(name="  ") == {"name": ["product.name_blank"]}
    assert said(base_unit="L") == {"base_unit": ["product.base_unit_fixed"]}


def test_an_archived_product_is_not_changed(stock: Shop, baba: StaffMember) -> None:
    # A stopped product is brought back first (Rudisha): a change to it would reach no screen.
    client = client_for(baba)
    form = changed_pumba(client, stock, of=PUMBA)
    with shop_context(stock):
        pumba = Product.objects.get(name=PUMBA)
        archive_product(pumba, version=pumba.version, reason="Msambazaji ameacha", by=None)

    refused = patch(client, stock, PUMBA, form | {"version": form["version"] + 1, "prescription_only": True})

    assert refused.json()["code"] == "product.archived"


def test_on_the_demo_a_visitor_is_refused_the_seeds_product(stock: Shop, baba: StaffMember, settings: Settings) -> None:
    # Jack, CAT-9: A. The stock here is made by the system (by=None), as the demo's seed makes its products.
    settings.DEMO_SEED = True
    client = client_for(baba)

    refused = patch(client, stock, PUMBA, changed_pumba(client, stock, of=PUMBA) | {"name": "xxx"})

    assert refused.json()["code"] == "demo.products_fixed"


# --- A kipimo through the route (CAT-11)
#
#     POST  /api/v1/catalog/units/                     + Ongeza kipimo: the kipimo and its price from today, once
#     PATCH /api/v1/catalog/units/{id}/                a kipimo's Badilisha: words, weighed, stopped or back, by version
#     POST  /api/v1/catalog/units/{id}/make-default/   Fanya cha kwanza, by version
#
# Each answers with its product's page. Each asks product.manage on every side the product is sold on, and the add
# price.change too, in the service; the route asks the key on a side at least, as a kipimo has no side of its own.

UNITS = "/api/v1/catalog/units/"


def named_unit(stock: Shop, name: str, of: str = PUMBA) -> SellingUnit:
    with shop_context(stock):
        return SellingUnit.objects.get(product__name=of, name=name)


def new_kilo(stock: Shop, of: str = PUMBA, **fields: Any) -> dict[str, Any]:
    # + Ongeza kipimo's Sheet, as the app sends it: a weighed kilo at 700, with the app's own ids (ADR-0007).
    with shop_context(stock):
        product_id = str(Product.objects.get(name=of).pk)
    return {
        "product": product_id,
        "id": str(uuid.uuid7()),
        "price_id": str(uuid.uuid7()),
        "name": "Kilo moja",
        "word_one": "kilo",
        "word_many": "kilo",
        "factor": "1",
        "is_weighed": True,
        "retail": "700",
        "jumla": None,
        "floor": None,
        **fields,
    }


def changed_unit(stock: Shop, called: str, of: str = PUMBA, **fields: Any) -> dict[str, Any]:
    # A kipimo's Badilisha, as the Sheet sends it: every field it holds, as it now reads, and the version it opened on.
    found = named_unit(stock, called, of)
    return {
        "version": found.version,
        "name": found.name,
        "word_one": found.word_one,
        "word_many": found.word_many,
        "is_weighed": found.is_weighed,
        "status": found.status,
        **fields,
    }


def unit_url(stock: Shop, name: str, of: str = PUMBA, action: str = "") -> str:
    return f"{UNITS}{named_unit(stock, name, of).pk}/{action}"


def test_meneja_adds_a_kipimo_and_gets_the_page(stock: Shop, baba: StaffMember) -> None:
    # The kilo and its price in one Hifadhi, answered with Pumba's page, the bag still the counter's first pick.
    answer = client_for(baba).post(UNITS, new_kilo(stock), format="json")

    assert answer.status_code == 201, answer.json()
    assert answer.json()["name"] == PUMBA
    assert [(unit["name"], unit["retail"]) for unit in answer.json()["units"]] == [
        ("Mfuko 50 kg", "65000.00"),
        ("Kilo", "1400.00"),
        ("Kilo moja", "700.00"),
    ]


def test_a_kipimo_sent_twice_makes_one(stock: Shop, baba: StaffMember) -> None:
    # The answer was lost on a slow line, and the phone sends the same Sheet again: one kilo, one price (ADR-0007).
    sent = new_kilo(stock)
    first = client_for(baba).post(UNITS, sent, format="json")
    again = client_for(baba).post(UNITS, sent, format="json")

    assert (first.status_code, again.status_code) == (201, 201)
    assert first.json() == again.json()
    with shop_context(stock):
        assert SellingUnit.objects.filter(name="Kilo moja").count() == 1
        assert Price.objects.filter(selling_unit__name="Kilo moja").count() == 1


def test_a_kipimos_mistakes_come_beside_their_boxes(stock: Shop, baba: StaffMember) -> None:
    # The service's own codes, each beside its box: a blank word, a name the product has, then a floor above retail.
    client = client_for(baba)

    def said(**fields: Any) -> Any:
        return client.post(UNITS, new_kilo(stock, **fields), format="json").json()["fields"]

    assert said(word_many=" ") == {"word_many": ["selling_unit.word_blank"]}
    assert said(name="kilo") == {"name": ["selling_unit.name_taken"]}
    assert said(floor="800") == {"floor": ["price.floor_above_retail"]}


def test_an_order_writer_on_foods_adds_a_kipimo_only_to_a_foods_product(stock: Shop, writer: StaffMember) -> None:
    # Pumba is sold on Vyakula alone: the writer adds its kilo. The lick is on Dawa too: refused, and nothing saved.
    client = client_for(writer)

    assert client.post(UNITS, new_kilo(stock), format="json").status_code == 201
    refused = client.post(UNITS, new_kilo(stock, of=LICK), format="json")
    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    with shop_context(stock):
        assert not SellingUnit.objects.filter(product__name=LICK, name="Kilo moja").exists()


def test_a_seller_adds_no_kipimo(stock: Shop, asha: StaffMember) -> None:
    # A seller holds no product.manage anywhere: refused before the form is read.
    refused = client_for(asha).post(UNITS, new_kilo(stock, of=AMITRAZ), format="json")
    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")


def test_a_product_the_person_doesnt_see_takes_no_kipimo(stock: Shop, writer: StaffMember) -> None:
    # Amitraz is sold on Dawa alone, which the Vyakula writer doesn't see: "not found" beside the product, as if it
    # were not there (03 §5.4), never a 403 that would tell them it exists.
    answer = client_for(writer).post(UNITS, new_kilo(stock, of=AMITRAZ), format="json")
    assert (answer.status_code, answer.json()["fields"]) == (400, {"product": ["does_not_exist"]})


def test_meneja_renames_a_kipimo_by_its_version(stock: Shop, baba: StaffMember) -> None:
    # The kilo becomes "Kilo 1", answered with the page; the same copy sent again is stale, refused 409, never lost.
    client = client_for(baba)
    form = changed_unit(stock, "Kilo", name="Kilo 1")

    answer = client.patch(unit_url(stock, "Kilo"), form, format="json")
    stale = client.patch(unit_url(stock, "Kilo 1"), form | {"name": "Kilo 2"}, format="json")

    assert answer.status_code == 200, answer.json()
    assert [unit["name"] for unit in answer.json()["units"]] == ["Mfuko 50 kg", "Kilo 1"]
    assert (stale.status_code, stale.json()["code"]) == (409, "version_conflict")


def test_a_kipimos_taken_name_is_said_beside_the_name(stock: Shop, baba: StaffMember) -> None:
    # The kilo renamed as the bag is: beside the name's box, not for the whole Sheet.
    answer = client_for(baba).patch(
        unit_url(stock, "Kilo"), changed_unit(stock, "Kilo", name="MFUKO 50 KG"), format="json"
    )
    assert (answer.status_code, answer.json()["fields"]) == (400, {"name": ["selling_unit.name_taken"]})


def test_meneja_stops_a_kipimo_and_brings_it_back(stock: Shop, baba: StaffMember) -> None:
    # Acha kipimo hiki: the kilo moves under Vilivyoachwa; Rudisha puts it back on the counter's list.
    client = client_for(baba)

    stopped = client.patch(unit_url(stock, "Kilo"), changed_unit(stock, "Kilo", status="archived"), format="json")
    back = client.patch(unit_url(stock, "Kilo"), changed_unit(stock, "Kilo", status="active"), format="json")

    assert [unit["name"] for unit in stopped.json()["stopped_units"]] == ["Kilo"]
    assert [unit["name"] for unit in stopped.json()["units"]] == ["Mfuko 50 kg"]
    assert [unit["name"] for unit in back.json()["units"]] == ["Mfuko 50 kg", "Kilo"]


def test_the_first_pick_is_never_stopped(stock: Shop, baba: StaffMember) -> None:
    # The bag is the counter's first pick: make another first, then stop it.
    answer = client_for(baba).patch(
        unit_url(stock, "Mfuko 50 kg"), changed_unit(stock, "Mfuko 50 kg", status="archived"), format="json"
    )
    assert (answer.status_code, answer.json()["fields"]) == (400, {"status": ["selling_unit.default_archived"]})


def test_meneja_makes_the_kilo_the_first_pick(stock: Shop, baba: StaffMember) -> None:
    # Fanya cha kwanza: the kilo first, by the version the Sheet opened on; the same version again is stale.
    client = client_for(baba)
    version = named_unit(stock, "Kilo").version

    answer = client.post(unit_url(stock, "Kilo", action="make-default/"), {"version": version}, format="json")
    stale = client.post(unit_url(stock, "Mfuko 50 kg", action="make-default/"), {"version": 0}, format="json")

    assert answer.status_code == 200, answer.json()
    assert [(unit["name"], unit["is_default"]) for unit in answer.json()["units"]] == [
        ("Kilo", True),
        ("Mfuko 50 kg", False),
    ]
    assert (stale.status_code, stale.json()["code"]) == (409, "version_conflict")


def test_an_order_writer_on_foods_changes_only_a_foods_products_kipimo(
    stock: Shop, foods: Side, writer: StaffMember
) -> None:
    # The lick's Kipande is sold on Dawa too: neither renamed nor made first by the Vyakula writer. Pumba's kilo is.
    client = client_for(writer)

    renamed = client.patch(
        unit_url(stock, "Kipande", of=LICK), changed_unit(stock, "Kipande", of=LICK, name="Kipande 1"), format="json"
    )
    first = client.post(unit_url(stock, "Kipande", of=LICK, action="make-default/"), {"version": 1}, format="json")
    own = client.patch(unit_url(stock, "Kilo"), changed_unit(stock, "Kilo", name="Kilo 1"), format="json")

    assert (renamed.status_code, first.status_code, own.status_code) == (403, 403, 200)


def test_a_seller_changes_no_kipimo(stock: Shop, asha: StaffMember) -> None:
    client = client_for(asha)
    renamed = client.patch(
        unit_url(stock, "Chupa", of=AMITRAZ), changed_unit(stock, "Chupa", of=AMITRAZ, name="Chupa 1"), format="json"
    )
    first = client.post(unit_url(stock, "Chupa", of=AMITRAZ, action="make-default/"), {"version": 1}, format="json")
    assert (renamed.status_code, first.status_code) == (403, 403)


def test_a_kipimo_of_a_product_the_person_doesnt_see_is_not_found(stock: Shop, writer: StaffMember) -> None:
    # Amitraz's Chupa, for the Vyakula writer: "not found", as if it were not there (03 §5.4).
    answer = client_for(writer).patch(
        unit_url(stock, "Chupa", of=AMITRAZ), changed_unit(stock, "Chupa", of=AMITRAZ), format="json"
    )
    assert answer.status_code == 404


def test_on_the_demo_a_visitor_is_refused_the_seeds_vipimo(stock: Shop, baba: StaffMember, settings: Settings) -> None:
    # Jack, CAT-9: A, for a product's vipimo too (CAT-11): the stock here is made by the system, as the seed's is.
    settings.DEMO_SEED = True
    client = client_for(baba)

    added = client.post(UNITS, new_kilo(stock), format="json")
    renamed = client.patch(unit_url(stock, "Kilo"), changed_unit(stock, "Kilo", name="xxx"), format="json")
    first = client.post(unit_url(stock, "Kilo", action="make-default/"), {"version": 1}, format="json")

    assert [reply.json()["code"] for reply in (added, renamed, first)] == ["demo.products_fixed"] * 3


# --- A product's row on a side through the route (CAT-11)
#
#     POST  /api/v1/catalog/product-sides/         + Weka upande: the product on one more side, once
#     PATCH /api/v1/catalog/product-sides/{id}/    a side's Badilisha: shelf, reorder level, off or on, by version
#
# Each answers with the product's page. Each asks product.manage on that side alone: a side's shelf is its own business.

PRODUCT_SIDES = "/api/v1/catalog/product-sides/"


def side_row(stock: Shop, of: str, side: Side) -> ProductSide:
    with shop_context(stock):
        return ProductSide.objects.get(product__name=of, side=side)


def put_on(stock: Shop, of: str, side: Side, **fields: Any) -> dict[str, Any]:
    # + Weka upande's Sheet, as the app sends it, with the row's own id (ADR-0007).
    with shop_context(stock):
        product_id = str(Product.objects.get(name=of).pk)
    return {
        "id": str(uuid.uuid7()),
        "product": product_id,
        "side": str(side.pk),
        "shelf_label": "Rafu 4",
        "reorder_level": "3",
        **fields,
    }


def changed_row(stock: Shop, of: str, side: Side, **fields: Any) -> dict[str, Any]:
    # A side's Badilisha, as the Sheet sends it: every field of the row, as it now reads, and the version it opened on.
    row = side_row(stock, of, side)
    return {
        "version": row.version,
        "sold_here": row.sold_here,
        "shelf_label": row.shelf_label,
        "reorder_level": None if row.reorder_level is None else str(row.reorder_level),
        "reorder_qty": None if row.reorder_qty is None else str(row.reorder_qty),
        **fields,
    }


def row_url(stock: Shop, of: str, side: Side) -> str:
    return f"{PRODUCT_SIDES}{side_row(stock, of, side).pk}/"


def rows_on_page(answer: Any) -> list[tuple[Any, ...]]:
    return [(row["side_name"], row["sold_here"], row["shelf_label"]) for row in answer.json()["side_rows"]]


def test_meneja_puts_a_product_on_a_side_and_gets_the_page(stock: Shop, side_a: Side, baba: StaffMember) -> None:
    # Dawa starts selling Pumba, on Rafu 4: answered with Pumba's page, both sides on it, Dawa no longer offered.
    answer = client_for(baba).post(PRODUCT_SIDES, put_on(stock, PUMBA, side_a), format="json")

    assert answer.status_code == 201, answer.json()
    assert rows_on_page(answer) == [("Dawa", True, "Rafu 4"), ("Vyakula", True, "")]
    assert answer.json()["sides_to_put_on"] == []
    assert side_row(stock, PUMBA, side_a).reorder_level == Decimal("3")


def test_a_side_sent_twice_makes_one_row(stock: Shop, side_a: Side, baba: StaffMember) -> None:
    # The answer was lost, and the phone sends the same Sheet again: the same row, never a refusal (ADR-0007).
    sent = put_on(stock, PUMBA, side_a)
    first = client_for(baba).post(PRODUCT_SIDES, sent, format="json")
    again = client_for(baba).post(PRODUCT_SIDES, sent, format="json")

    assert (first.status_code, again.status_code) == (201, 201)
    assert first.json() == again.json()


def test_putting_on_a_side_asks_the_key_on_that_side(
    stock: Shop, foods: Side, asha: StaffMember, writer: StaffMember, give_role: GiveRole
) -> None:
    # Asha sells on Vyakula too, so sees it, but holds no product.manage there: refused. The Vyakula writer doesn't see
    # Dawa, so for them Dawa is "not found" beside the side's box, as if it were not there (03 §5.4).
    give_role(asha, RoleTemplate.SELLER, foods)

    refused = client_for(asha).post(PRODUCT_SIDES, put_on(stock, AMITRAZ, foods), format="json")
    with shop_context(stock):
        dawa = Side.objects.get(code="D")
    hidden = client_for(writer).post(PRODUCT_SIDES, put_on(stock, PUMBA, dawa), format="json")

    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    assert (hidden.status_code, hidden.json()["fields"]) == (400, {"side": ["does_not_exist"]})


def test_meneja_changes_a_sides_shelf_and_switches_it_off_and_on(stock: Shop, side_a: Side, baba: StaffMember) -> None:
    # The lick moves to Rafu 3 on Dawa; Ondoa upande huu: haiuzwi hapa, the row kept (rule 7); Rudisha upande huu.
    client = client_for(baba)

    moved = client.patch(
        row_url(stock, LICK, side_a), changed_row(stock, LICK, side_a, shelf_label="Rafu 3"), format="json"
    )
    off = client.patch(row_url(stock, LICK, side_a), changed_row(stock, LICK, side_a, sold_here=False), format="json")
    on = client.patch(row_url(stock, LICK, side_a), changed_row(stock, LICK, side_a, sold_here=True), format="json")

    assert moved.status_code == 200, moved.json()
    assert rows_on_page(moved) == [("Dawa", True, "Rafu 3"), ("Vyakula", True, "")]
    assert rows_on_page(off) == [("Dawa", False, "Rafu 3"), ("Vyakula", True, "")]
    assert [side["name"] for side in off.json()["sides"]] == ["Vyakula"]
    assert rows_on_page(on) == [("Dawa", True, "Rafu 3"), ("Vyakula", True, "")]


def test_the_last_side_stays_on(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # Pumba is sold on Vyakula alone: taking it off would sell it nowhere. Said beside the switch; Acha kuuza instead.
    answer = client_for(baba).patch(
        row_url(stock, PUMBA, foods), changed_row(stock, PUMBA, foods, sold_here=False), format="json"
    )
    assert (answer.status_code, answer.json()["fields"]) == (400, {"sold_here": ["product.last_side"]})


def test_a_sides_mistakes_come_beside_their_boxes(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # The table's own codes, each beside its box.
    answer = client_for(baba).patch(
        row_url(stock, PUMBA, foods),
        changed_row(stock, PUMBA, foods, reorder_level="-1", reorder_qty="0"),
        format="json",
    )
    assert answer.json()["fields"] == {
        "reorder_level": ["product_side.reorder_level_negative"],
        "reorder_qty": ["product_side.reorder_qty_not_positive"],
    }


def test_a_stale_side_is_refused_never_lost(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # Two people open Pumba's Vyakula Sheet; the first saves Rafu 2. The second's copy is old: 409, Rafu 2 kept.
    client = client_for(baba)
    form = changed_row(stock, PUMBA, foods)
    assert (
        client.patch(row_url(stock, PUMBA, foods), form | {"shelf_label": "Rafu 2"}, format="json").status_code == 200
    )

    refused = client.patch(row_url(stock, PUMBA, foods), form | {"shelf_label": "Rafu 9"}, format="json")

    assert (refused.status_code, refused.json()["code"]) == (409, "version_conflict")
    assert side_row(stock, PUMBA, foods).shelf_label == "Rafu 2"


def test_an_order_writer_on_foods_changes_only_the_foods_row(
    stock: Shop, side_a: Side, foods: Side, writer: StaffMember
) -> None:
    # The lick's Vyakula row is the writer's, though Dawa sells it too; its Dawa row, on a side they don't see, is
    # "not found" (03 §5.4).
    client = client_for(writer)

    own = client.patch(
        row_url(stock, LICK, foods), changed_row(stock, LICK, foods, shelf_label="Rafu 1"), format="json"
    )
    other = client.patch(row_url(stock, LICK, side_a), changed_row(stock, LICK, side_a), format="json")

    assert (own.status_code, other.status_code) == (200, 404)


def test_an_order_writer_takes_the_lick_off_foods_and_is_offered_no_way_back(
    stock: Shop, side_a: Side, foods: Side, writer: StaffMember, baba: StaffMember
) -> None:
    # Jack, CAT-11's review: B. The lick's Vyakula row is Vyakula's business, so the writer may take it off; the lick is
    # then sold on Dawa alone, a side they don't see. The answer says so: their row is no longer theirs to change (no
    # Rudisha the route would refuse), and the page is "not found" from then on. Meneja, who sees Dawa, puts it back.
    client = client_for(writer)

    off = client.patch(row_url(stock, LICK, foods), changed_row(stock, LICK, foods, sold_here=False), format="json")

    assert off.status_code == 200
    [row] = off.json()["side_rows"]
    assert (row["side_name"], row["sold_here"], row["may_change"]) == ("Vyakula", False, False)
    assert page(client, LICK, shop=stock).status_code == 404
    back = client_for(baba).patch(
        row_url(stock, LICK, foods), changed_row(stock, LICK, foods, sold_here=True), format="json"
    )
    assert back.status_code == 200


def test_a_seller_changes_no_side_row(stock: Shop, foods: Side, baraka: StaffMember) -> None:
    answer = client_for(baraka).patch(
        row_url(stock, PUMBA, foods), changed_row(stock, PUMBA, foods, shelf_label="Rafu 1"), format="json"
    )
    assert (answer.status_code, answer.json()["code"]) == (403, "permission_denied")


def test_on_the_demo_a_visitor_is_refused_the_seeds_sides(
    stock: Shop, side_a: Side, foods: Side, baba: StaffMember, settings: Settings
) -> None:
    # Jack, CAT-9: A, for a product's sides too (CAT-11): the stock here is made by the system, as the seed's is.
    settings.DEMO_SEED = True
    client = client_for(baba)

    put = client.post(PRODUCT_SIDES, put_on(stock, PUMBA, side_a), format="json")
    changed = client.patch(
        row_url(stock, PUMBA, foods), changed_row(stock, PUMBA, foods, shelf_label="xxx"), format="json"
    )

    assert [reply.json()["code"] for reply in (put, changed)] == ["demo.products_fixed"] * 2


# --- Acha kuuza and Rudisha: a product stopped and brought back through the route, each with why (CAT-9)
#
#     POST /api/v1/catalog/products/{id}/archive/       Acha kuuza: version and reason
#     POST /api/v1/catalog/products/{id}/bring-back/    Rudisha: version and reason
#
# Each answers with the product's page; a stopped product's page says when it stopped and why, from the audit trail.


def acted(
    client: APIClient, shop: Shop, name: str, action: str, reason: str = "Msambazaji ameacha", **sent: Any
) -> Any:
    # The Sheet's one button: the product's version as its page read it, and why, unless told otherwise.
    with shop_context(shop):
        found = Product.objects.get(name=name)
    form = {"version": found.version, "reason": reason, **sent}
    return client.post(f"{PRODUCTS}{found.pk}/{action}/", form, format="json")


def test_meneja_stops_a_product_with_why(stock: Shop, baba: StaffMember) -> None:
    # Acha kuuza on Pumba: it leaves Bidhaa, its page says when and why, and the audit trail names who (02 §13).
    client = client_for(baba)

    answer = acted(client, stock, PUMBA, "archive")

    assert answer.status_code == 200, answer.json()
    found = answer.json()
    assert (found["status"], found["stopped_reason"]) == ("archived", "Msambazaji ameacha")
    assert found["stopped_at"] is not None
    assert PUMBA not in names(client)
    with shop_context(stock):
        line = AuditEvent.objects.get(action=AuditAction.PRODUCT_ARCHIVE)
    assert (line.created_by_id, line.reason) == (baba.pk, "Msambazaji ameacha")


def test_an_active_products_page_says_no_stop(stock: Shop, baba: StaffMember) -> None:
    found = page(client_for(baba), PUMBA, shop=stock).json()

    assert (found["stopped_at"], found["stopped_reason"]) == (None, None)


def test_meneja_brings_a_product_back_with_why(stock: Shop, baba: StaffMember) -> None:
    # Rudisha: back on Bidhaa, on the sides it was sold on, its page with no stop; the last stop is the one shown.
    client = client_for(baba)
    acted(client, stock, PUMBA, "archive", reason="Imeisha sokoni")

    answer = acted(client, stock, PUMBA, "bring-back", reason="Imerudi sokoni")

    assert answer.status_code == 200, answer.json()
    found = answer.json()
    assert (found["status"], found["stopped_at"], found["stopped_reason"]) == ("active", None, None)
    assert [side["name"] for side in found["sides"]] == ["Vyakula"]
    assert PUMBA in names(client)
    acted(client, stock, PUMBA, "archive", reason="Msambazaji ameacha tena")
    assert page(client, PUMBA, shop=stock).json()["stopped_reason"] == "Msambazaji ameacha tena"


def test_stopping_and_bringing_back_need_why(stock: Shop, baba: StaffMember) -> None:
    # T3: always why, said beside the Sheet's box, and nothing changed.
    client = client_for(baba)

    assert acted(client, stock, PUMBA, "archive", reason="  ").json()["fields"] == {
        "reason": ["product.reason_required"]
    }
    acted(client, stock, PUMBA, "archive")
    assert acted(client, stock, PUMBA, "bring-back", reason="").json()["fields"] == {
        "reason": ["product.reason_required"]
    }
    assert page(client, PUMBA, shop=stock).json()["status"] == "archived"


def test_a_bring_back_of_a_taken_name_is_said_beside_the_name(stock: Shop, foods: Side, baba: StaffMember) -> None:
    # Pumba stopped, and a new Pumba added since: two active Pumbas would be one to a seller searching. The Sheet shows
    # it, with what to do: rename the other first.
    client = client_for(baba)
    acted(client, stock, PUMBA, "archive")
    with shop_context(stock):
        old = Product.objects.get(name=PUMBA)
    assert client.post(PRODUCTS, new_pumba(foods, name=PUMBA), format="json").status_code == 201

    refused = client.post(
        f"{PRODUCTS}{old.pk}/bring-back/", {"version": old.version, "reason": "Imerudi"}, format="json"
    )

    assert refused.json()["fields"] == {"name": ["product.name_taken"]}


def test_an_order_writer_on_foods_stops_only_a_foods_product(
    stock: Shop, writer: StaffMember, baba: StaffMember
) -> None:
    # Jack, CAT-1: B. Pumba is Vyakula's alone: the writer stops it and brings it back. The lick leaves Dawa's counter
    # too, so the writer is refused it.
    client = client_for(writer)

    assert acted(client, stock, PUMBA, "archive").status_code == 200
    assert acted(client, stock, PUMBA, "bring-back").status_code == 200
    refused = acted(client, stock, LICK, "archive")
    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")


def test_a_seller_stops_no_product(stock: Shop, asha: StaffMember, baba: StaffMember) -> None:
    refused = acted(client_for(asha), stock, AMITRAZ, "archive")

    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    assert page(client_for(baba), AMITRAZ, shop=stock).json()["status"] == "active"


def test_a_stale_version_stops_nothing(stock: Shop, baba: StaffMember) -> None:
    # The page was read before someone renamed Pumba: its Acha kuuza is refused, 409, and the screen reads it again.
    client = client_for(baba)
    with shop_context(stock):
        old_version = Product.objects.get(name=PUMBA).version
    patch(client, stock, PUMBA, changed_pumba(client, stock, prescription_only=True))

    refused = acted(client, stock, PUMBA, "archive", version=old_version)

    assert (refused.status_code, refused.json()["code"]) == (409, "version_conflict")


def test_on_the_demo_a_visitor_stops_none_of_the_seeds_products(
    stock: Shop, baba: StaffMember, settings: Settings
) -> None:
    settings.DEMO_SEED = True

    assert acted(client_for(baba), stock, PUMBA, "archive").json()["code"] == "demo.products_fixed"


# --- Zisizouzwa tena: the stopped products (CAT-9)
#
#     GET /api/v1/catalog/products/stopped/   the stopped products the person sees, newest stop first, 50 at a time
#
# Each line: its name, the sides it was sold on that the person sees, when it stopped and why. Bidhaa's own list counts
# them, for its link "Zisizouzwa tena (2)".

STOPPED = f"{PRODUCTS}stopped/"


def stop(shop: Shop, name: str, reason: str) -> None:
    with shop_context(shop):
        found = Product.objects.get(name=name, status="active")
        archive_product(found, version=found.version, reason=reason, by=None)


def test_the_stopped_list_shows_newest_first_with_when_and_why(stock: Shop, baba: StaffMember) -> None:
    stop(stock, SOAP, "Imeisha muda wake sokoni")
    stop(stock, PUMBA, "Msambazaji ameacha")

    answer = client_for(baba).get(STOPPED)

    assert answer.status_code == 200, answer.json()
    lines = answer.json()["results"]
    assert [(line["name"], line["sides"], line["stopped_reason"]) for line in lines] == [
        (PUMBA, ["Vyakula"], "Msambazaji ameacha"),
        (SOAP, ["Dawa"], "Imeisha muda wake sokoni"),
    ]
    assert all(line["stopped_at"] for line in lines)
    assert set(lines[0]) == {"id", "name", "sides", "stopped_at", "stopped_reason"}


def test_two_stopped_products_of_one_name_both_show_across_pages(
    stock: Shop, foods: Side, baba: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CAT-3's note: stopped names can repeat (Pumba stopped, a new Pumba added, stopped too), so this list never marks
    # its place by the name: each stop keeps one place, one a page here.
    monkeypatch.setattr(StoppedPage, "page_size", 1)
    stop(stock, PUMBA, "Ya kwanza")
    product(stock, PUMBA, foods)
    stop(stock, PUMBA, "Ya pili")
    client = client_for(baba)

    first = client.get(STOPPED).json()
    second = client.get(first["next"]).json()

    assert [line["stopped_reason"] for line in first["results"] + second["results"]] == ["Ya pili", "Ya kwanza"]
    assert second["next"] is None


def test_the_stopped_list_keeps_to_the_sides_a_person_sees(stock: Shop, asha: StaffMember, baraka: StaffMember) -> None:
    # Pumba was Vyakula's alone: Baraka, on Vyakula, finds it; Asha, on Dawa, doesn't learn it was there.
    stop(stock, PUMBA, "Msambazaji ameacha")

    assert [line["name"] for line in client_for(baraka).get(STOPPED).json()["results"]] == [PUMBA]
    assert client_for(asha).get(STOPPED).json()["results"] == []


def test_the_list_counts_the_stopped_products_a_person_sees(
    stock: Shop, asha: StaffMember, baraka: StaffMember
) -> None:
    # For Bidhaa's link, "Zisizouzwa tena (1)": the same sides as the stopped list.
    stop(stock, PUMBA, "Msambazaji ameacha")

    assert client_for(baraka).get(PRODUCTS).json()["stopped"] == 1
    assert client_for(asha).get(PRODUCTS).json()["stopped"] == 0


def test_only_the_first_page_counts_the_stopped_products(
    stock: Shop, baraka: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Bidhaa reads the count from its first page alone: a later page, asked as the person scrolls, skips the count's
    # query and says 0, so a long list costs no extra count per page.
    monkeypatch.setattr(ProductPage, "page_size", 1)
    stop(stock, PUMBA, "Msambazaji ameacha")
    client = client_for(baraka)
    first = client.get(PRODUCTS).json()
    second = client.get(first["next"]).json()

    assert first["stopped"] == 1
    assert second["stopped"] == 0


def test_the_stopped_list_costs_the_same_queries_for_many(stock: Shop, side_a: Side, baba: StaffMember) -> None:
    # One query for a page's sides and one for its stops, never one per line.
    def queries() -> int:
        with CaptureQueriesContext(connection) as asked:
            assert client_for(baba).get(STOPPED).status_code == 200
        return len(asked)

    stop(stock, PUMBA, "Msambazaji ameacha")
    for_one = queries()
    for number in range(10):
        product(stock, f"Bidhaa {number}", side_a)
        stop(stock, f"Bidhaa {number}", "Imeisha")

    assert queries() == for_one
