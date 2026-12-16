"""apps/catalog/tests/test_tag_routes.py — the shop's Lebo, as Bidhaa mpya's form ticks them (CAT-4, 03 §5.10).

    GET /api/v1/catalog/tags/    every tag of the shop, by group, then by name, in one answer

A tag is the whole shop's: one list of words serves both sides' searches (CAT-1). So whoever works on a side sees every
one, and a person who works on none, such as one suspended, sees none. Adding and changing a tag come with CAT-10.

    shop      sides                    who asks
    MFANO     Dawa (D), Vyakula (F)    Baba, the owner; Baraka, a seller on Vyakula

Fake data only: the repo is public (03 §10).
"""

import uuid
from collections.abc import Callable

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import TagGroup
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
def foods(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def baba(staff_a2: StaffMember, give_role: GiveRole) -> StaffMember:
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
    assert [(tag["group"], tag["name"]) for tag in answer.json()] == [
        ("animal", "Kuku"),
        ("animal", "Ng'ombe"),
        ("type", "Madini"),
        ("use", "Kupe"),
        ("use", "Minyoo"),
    ]
    assert set(answer.json()[0]) == {"id", "group", "name"}


def test_a_seller_on_one_side_sees_every_tag(words: Shop, baraka: StaffMember) -> None:
    # The whole shop's words: a Vyakula seller sees Kupe too, as no tag belongs to one side.
    assert len(client_for(baraka).get(TAGS).json()) == 5


def test_a_suspended_person_sees_no_tags(words: Shop, baraka: StaffMember) -> None:
    with shop_context(words):
        suspend(baraka, by=None, reason="Hakuja kazini siku 3")
    # Suspended, he holds no key, so sees no side, and no word of the shop's.
    assert client_for(baraka).get(TAGS).json() == []


def test_another_shops_tags_never_show(words: Shop, staff_b: StaffMember, give_role: GiveRole) -> None:
    # Shop B's owner asks: none of shop A's words.
    give_role(staff_b, RoleTemplate.OWNER, None)
    assert client_for(staff_b).get(TAGS).json() == []
