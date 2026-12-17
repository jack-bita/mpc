"""apps/catalog/tests/test_product_photo.py — a product's photo (CAT-8): the row that names it, and who may open it.

A product shows one photo, set on its page in the office: Pumba ya mahindi's bag. `Product.photo` links to its
`Attachment`, of the kind `product_photo` (apps/control/models.py). A product is sold on sides, and someone who sees
none of its sides must not learn it exists (PPL-5), so its photo opens only through the product's own route, which
asks its sides: the office's general file route (CTRL-3), which asks no side, refuses it.

The shop: shop A with Dawa (side_a); staff_a holds every key there (the Owner role on every side). Fake data only: the
repo is public (03 §10).
"""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db.models import Model
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product
from apps.control.models import Attachment, AttachmentKind
from apps.control.services import adding_attachment
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import StaffMember
from apps.shops.models import Side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

# A made-up photo: the first bytes of a JPEG, then words that are no picture.
JPEG = b"\xff\xd8\xff\xe0" + b"a bag of bran, made up " * 40


@pytest.fixture
def owner(staff_a: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # Holds every key on every side, so nothing in these tests is refused for want of one.
    give_role(staff_a, RoleTemplate.OWNER, None)
    return staff_a


@pytest.fixture
def pumba(shop_a: Model, side_a: Side) -> Product:
    with shop_context(shop_a):
        return add_product(
            side_a.shop,
            product_id=uuid.uuid7(),
            name="Pumba ya mahindi",
            base_unit="kg",
            sides=[StartingSide(side_a)],
            by=None,
        )


def client_for(staff: Any) -> APIClient:
    # The way the office screens call: logged in as this person, at their shop (backend/conftest.py).
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)
    return client


def a_photo_of(product: Product, by: StaffMember) -> Attachment:
    # A product's photo kept whole, as an office screen's is (adding_attachment, PPL-9), and named by the product.
    with (
        shop_context(product.shop_id),
        adding_attachment(
            id=uuid.uuid7(), kind=AttachmentKind.PRODUCT_PHOTO, subject=product, content=JPEG, by=by
        ) as photo,
    ):
        Product.objects.filter(pk=product.pk).update(photo=photo)
    return photo


def test_a_product_starts_with_no_photo(pumba: Product) -> None:
    # Every product added before CAT-8, and every one added since, shows none until someone sets one: its box on Bidhaa
    # shows no picture (Jack, CAT-3: A).
    assert pumba.photo is None


def test_a_product_names_its_photo(shop_a: Model, owner: StaffMember, pumba: Product) -> None:
    photo = a_photo_of(pumba, owner)

    with shop_context(shop_a):
        assert Product.objects.get(pk=pumba.pk).photo == photo


def test_a_product_photo_never_opens_through_the_general_file_route(owner: StaffMember, pumba: Product) -> None:
    # Even for the owner, who sees every side: the general route asks no side, so it never hands one out, and the
    # answer says nothing of the photo, as for anyone without a kind's key (CTRL-3).
    photo = a_photo_of(pumba, owner)

    answer = client_for(owner).get(f"/api/v1/control/attachments/{photo.pk}/file/")

    assert answer.status_code == 403
    assert answer.json()["code"] == "permission_denied"
