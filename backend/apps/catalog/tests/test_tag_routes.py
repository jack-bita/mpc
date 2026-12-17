"""apps/catalog/tests/test_tag_routes.py — the shop's Lebo: Bidhaa mpya's form ticks them (CAT-4), Lebo za duka adds and
fixes them (CAT-10, 03 §5.10).

    GET   /api/v1/catalog/tags/        every tag of the shop, by group, then by name, in one answer, with whether
                                       the person may add one and change one
    POST  /api/v1/catalog/tags/        + Ongeza lebo: a tag in its group, with its synonyms (CreateOnceMixin)
    PATCH /api/v1/catalog/tags/{id}/   Badilisha: its name and synonyms, by the version read (EditMixin)

A tag is the whole shop's: one list of words serves both sides' searches (CAT-1). So whoever works on a side sees every
one, and a person who works on none, such as one suspended, sees none. Adding one asks product.manage on a side at
least; changing one, on every side of the shop, as it changes how every product carrying it is found.

    shop      sides                    who asks
    MFANO     Dawa (D), Vyakula (F)    Baba, the owner; Baraka, a seller on Vyakula; Neema, an Order writer on Vyakula

Fake data only: the repo is public (03 §10).
"""

import uuid
from collections.abc import Callable

import pytest
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.catalog.models import Tag, TagGroup
from apps.catalog.services import add_tag
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import StaffMember, User
from apps.people.services import add_staff, suspend
from apps.shops.models import Shop, Side
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

TAGS = "/api/v1/catalog/tags/"


def client_for(staff: StaffMember) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)  # type: ignore[arg-type]
    return client


@pytest.fixture
def foods(shop_a: Shop, side_a: Side) -> Side:
    # Vyakula beside Dawa (side_a), so the shop has the two sides the who-may tests need.
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def baba(staff_a2: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # The shop has Dawa at least (side_a): a shop with no side refuses every person's tag change (CAT-10's review).
    give_role(staff_a2, RoleTemplate.OWNER, None)
    return staff_a2


@pytest.fixture
def baraka(shop_a: Shop, foods: Side, give_role: GiveRole) -> StaffMember:
    user = User.objects.create_user(full_name="Baraka Mfano")
    with shop_context(shop_a):
        staff = add_staff(shop=shop_a, user=user, display_name="Baraka", by=None)
    give_role(staff, RoleTemplate.SELLER, foods)
    return staff


@pytest.fixture
def neema(staff_a: StaffMember, foods: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone: product.manage there, nowhere else (PPL-3's template).
    give_role(staff_a, RoleTemplate.ORDER_WRITER, foods)
    return staff_a


@pytest.fixture
def words(shop_a: Shop) -> Shop:
    # Typed in no order, as a shop adds them over the months.
    with shop_context(shop_a):
        for group, name in (
            (TagGroup.USE, "Minyoo"),
            (TagGroup.ANIMAL, "Ng'ombe"),
            (TagGroup.USE, "Kupe"),
            (TagGroup.ANIMAL, "Kuku"),
            (TagGroup.TYPE, "Madini"),
        ):
            add_tag(shop_a, tag_id=uuid.uuid7(), group=group, name=name, synonyms=["neno"], by=None)
    return shop_a


def test_the_tags_come_by_group_then_name_in_one_answer(words: Shop, baba: StaffMember) -> None:
    # A shop holds dozens, so the form gets them all at once, never in pages; each with its id, its group and its name,
    # in the order tags_of reads a product's, so the form and the product's page show them alike.
    answer = client_for(baba).get(TAGS)

    assert answer.status_code == 200
    assert [(tag["group"], tag["name"]) for tag in answer.json()["tags"]] == [
        ("animal", "Kuku"),
        ("animal", "Ng'ombe"),
        ("type", "Madini"),
        ("use", "Kupe"),
        ("use", "Minyoo"),
    ]
    # Lebo za duka shows each one's synonyms, and Badilisha sends the version it opened on (CAT-10).
    assert answer.json()["tags"][0] == {
        "id": answer.json()["tags"][0]["id"],
        "group": "animal",
        "name": "Kuku",
        "synonyms": ["neno"],
        "version": 1,
    }


def test_a_seller_on_one_side_sees_every_tag(words: Shop, baraka: StaffMember) -> None:
    # The whole shop's words: a Vyakula seller sees Kupe too, as no tag belongs to one side.
    assert len(client_for(baraka).get(TAGS).json()["tags"]) == 5


def test_a_suspended_person_sees_no_tags(words: Shop, baraka: StaffMember) -> None:
    with shop_context(words):
        suspend(baraka, by=None, reason="Hakuja kazini siku 3")
    # Suspended, he holds no key, so sees no side, and no word of the shop's.
    assert client_for(baraka).get(TAGS).json() == {"tags": [], "may_add": False, "may_change": False}


def test_another_shops_tags_never_show(words: Shop, staff_b: StaffMember, give_role: GiveRole) -> None:
    # Shop B's owner asks: none of shop A's words.
    give_role(staff_b, RoleTemplate.OWNER, None)
    assert client_for(staff_b).get(TAGS).json()["tags"] == []


def _kupe(shop: Shop) -> Tag:
    with shop_context(shop):
        return Tag.objects.get(name="Kupe")


def _new(name: str = "Nguruwe", group: str = "animal", **more: object) -> dict[str, object]:
    return {"id": str(uuid.uuid7()), "group": group, "name": name, "synonyms": ["pig", " pigs ", ""], **more}


def test_the_answer_says_who_may_add_and_change(
    words: Shop, baba: StaffMember, neema: StaffMember, baraka: StaffMember
) -> None:
    # The page shows + Ongeza lebo and Badilisha only to whoever the services would let through, from the same rule:
    # Baba on every side does both; Neema, with product.manage on Vyakula alone, adds, as a new word changes no product,
    # and never changes one, as a change reaches Dawa's searches too; Baraka, a seller, does neither.
    def may(staff: StaffMember) -> tuple[bool, bool]:
        answer = client_for(staff).get(TAGS).json()
        return answer["may_add"], answer["may_change"]

    assert may(baba) == (True, True)
    assert may(neema) == (True, False)
    assert may(baraka) == (False, False)


def test_meneja_adds_a_lebo(words: Shop, baba: StaffMember) -> None:
    # + Ongeza lebo: Nguruwe in Mnyama, with what customers say for it, tidied as the service tidies them. The answer
    # is the tag as the page shows it.
    sent = _new()
    answer = client_for(baba).post(TAGS, sent, format="json")

    assert answer.status_code == 201
    assert answer.json() == {
        "id": sent["id"],
        "group": "animal",
        "name": "Nguruwe",
        "synonyms": ["pig", "pigs"],
        "version": 1,
    }
    with shop_context(words):
        assert Tag.objects.get(pk=str(sent["id"])).created_by_id == baba.pk


def test_a_lebo_sent_twice_makes_one(words: Shop, baba: StaffMember) -> None:
    # The answer lost on a slow line, Hifadhi sent again with the same id: one Nguruwe, and the same answer.
    sent = _new()
    first = client_for(baba).post(TAGS, sent, format="json")
    again = client_for(baba).post(TAGS, sent, format="json")

    assert (first.status_code, again.json()) == (201, first.json())
    with shop_context(words):
        assert Tag.objects.filter(name="Nguruwe").count() == 1


def test_a_taken_or_blank_name_is_said_beside_jina(words: Shop, baba: StaffMember) -> None:
    # Kupe is in Matumizi already, whatever the letter case; and a name of spaces is none. Each beside the name's box.
    taken = client_for(baba).post(TAGS, _new("KUPE", "use"), format="json")
    blank = client_for(baba).post(TAGS, _new("  "), format="json")

    assert (taken.status_code, taken.json()["fields"]) == (400, {"name": ["tag.name_taken"]})
    assert (blank.status_code, blank.json()["fields"]) == (400, {"name": ["tag.name_blank"]})


def test_the_group_must_be_one_of_the_four(words: Shop, baba: StaffMember) -> None:
    # The Sheet ticks none for the person: a lebo sent with no group, or a fifth, is refused beside Kundi.
    no_group = _new()
    del no_group["group"]
    fifth = client_for(baba).post(TAGS, _new(group="colour"), format="json")

    assert client_for(baba).post(TAGS, no_group, format="json").json()["fields"] == {"group": ["required"]}
    assert fifth.json()["fields"] == {"group": ["invalid_choice"]}


def test_meneja_changes_a_lebos_name_and_words(words: Shop, baba: StaffMember) -> None:
    # Badilisha: Kupe gets the words customers say; its group stays, whatever is sent, as a word moved to another group
    # is another lebo (CAT-1).
    kupe = _kupe(words)
    sent = {"version": 1, "name": "Kupe", "synonyms": ["dawa ya kupe", "ticks"], "group": "type"}
    answer = client_for(baba).patch(f"{TAGS}{kupe.pk}/", sent, format="json")

    assert answer.status_code == 200
    assert answer.json() == {
        "id": str(kupe.pk),
        "group": "use",
        "name": "Kupe",
        "synonyms": ["dawa ya kupe", "ticks"],
        "version": 2,
    }


def test_a_stale_lebo_is_refused_never_lost(words: Shop, baba: StaffMember) -> None:
    # Two Sheets opened on Kupe at version 1: the first Hifadhi wins, the second is told, and the first change stays.
    url = f"{TAGS}{_kupe(words).pk}/"
    client_for(baba).patch(url, {"version": 1, "name": "Kupe", "synonyms": ["ticks"]}, format="json")
    stale = client_for(baba).patch(url, {"version": 1, "name": "Kupee", "synonyms": []}, format="json")

    assert (stale.status_code, stale.json()["code"]) == (409, "version_conflict")
    assert (_kupe(words).synonyms, _kupe(words).version) == (["ticks"], 2)


def test_an_order_writer_on_foods_adds_a_lebo_and_is_refused_a_change(words: Shop, neema: StaffMember) -> None:
    # Neema adds Nguruwe for Vyakula's pig feed; renaming Kupe would change how Dawa's tick medicines are found, so the
    # service refuses her, and Kupe stays.
    added = client_for(neema).post(TAGS, _new(), format="json")
    refused = client_for(neema).patch(
        f"{TAGS}{_kupe(words).pk}/", {"version": 1, "name": "Kupee", "synonyms": []}, format="json"
    )

    assert added.status_code == 201
    assert (refused.status_code, refused.json()["code"]) == (403, "permission_denied")
    assert _kupe(words).name == "Kupe"


def test_a_seller_neither_adds_nor_changes_a_lebo(words: Shop, baraka: StaffMember) -> None:
    # Baraka holds product.manage nowhere: refused before the service is called, a change before its form is read,
    # an add once its form's shape is checked (CreateOnceMixin reads the form first).
    added = client_for(baraka).post(TAGS, _new(), format="json")
    changed = client_for(baraka).patch(
        f"{TAGS}{_kupe(words).pk}/", {"version": 1, "name": "Kupee", "synonyms": []}, format="json"
    )

    assert (added.status_code, changed.status_code) == (403, 403)
    with shop_context(words):
        assert not Tag.objects.filter(name="Nguruwe").exists()


def test_another_shops_lebo_is_not_found(words: Shop, staff_b: StaffMember, give_role: GiveRole) -> None:
    # Shop B's owner sends shop A's Kupe's id: not found, as if it were not there (03 §5.4).
    give_role(staff_b, RoleTemplate.OWNER, None)
    answer = client_for(staff_b).patch(
        f"{TAGS}{_kupe(words).pk}/", {"version": 1, "name": "Kupee", "synonyms": []}, format="json"
    )

    assert answer.status_code == 404
    assert _kupe(words).name == "Kupe"


def test_a_suspended_person_neither_adds_nor_changes_a_lebo(words: Shop, neema: StaffMember) -> None:
    # CAT-10's review: Neema may add a lebo, until she is suspended: then she holds no key anywhere (X2), and both are
    # refused, never saved. Her add is refused for the key (403); her change finds no Kupe at all (404), as she sees no
    # side, and so no lebo, as the list shows her none: "not found", as if it were not there (03 §5.4).
    with shop_context(words):
        suspend(neema, by=None, reason="Hakuja kazini siku 3")
    added = client_for(neema).post(TAGS, _new(), format="json")
    changed = client_for(neema).patch(
        f"{TAGS}{_kupe(words).pk}/", {"version": 1, "name": "Kupee", "synonyms": []}, format="json"
    )

    assert (added.status_code, changed.status_code) == (403, 404)
    with shop_context(words):
        assert not Tag.objects.filter(name="Nguruwe").exists()
    assert _kupe(words).name == "Kupe"


def test_on_the_demo_the_seeds_lebo_is_refused_through_the_route(
    words: Shop, baba: StaffMember, settings: Settings
) -> None:
    # CAT-10's review: the demo's refusal as the Sheet gets it, a 400 with its code, the seed's Kupe left as made.
    settings.DEMO_SEED = True
    refused = client_for(baba).patch(
        f"{TAGS}{_kupe(words).pk}/", {"version": 1, "name": "xxx", "synonyms": []}, format="json"
    )

    assert (refused.status_code, refused.json()["code"]) == (400, "demo.tags_fixed")
    assert (_kupe(words).name, _kupe(words).version) == ("Kupe", 1)
