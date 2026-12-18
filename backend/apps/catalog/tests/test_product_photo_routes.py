"""apps/catalog/tests/test_product_photo_routes.py — a product's photo through its own routes (CAT-8).

    PUT  /api/v1/catalog/products/{id}/photo/?photo=<its id>&instead_of=<the one shown>   Piga picha, Chagua picha
    POST /api/v1/catalog/products/{id}/remove-photo/   {photo, reason}                      Ondoa picha
    GET  /api/v1/catalog/products/{id}/photo/?photo=<its id>                               the photo itself

The two changes answer with the product's page, its photo included; the list's boxes and the page carry `photo`, the
photo's id or null. Who may set or remove it is set_product_photo's (test_product_photo.py); here, what the routes add:
the product found among those sold on a side the person sees, before anything sent is read, so another shop's, or one
on a side they don't see, is "not found"; the body read from its length first; an id another shop holds, `id.taken`;
and the photo handed out to whoever sees the product, the browser keeping it only under its own id.

The shop: shop A with Dawa (side_a) and Vyakula (foods_a). Baba (staff_a) holds every key; the seller (staff_a2) sells
on Vyakula alone. Pumba is sold on Vyakula, the dewormer on Dawa. Fake data only: the repo is public (03 §10).
"""

import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product, set_product_photo
from apps.control.models import LARGEST_FILE, Attachment, AttachmentKind
from apps.control.services import expect_attachment
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import shop_context
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side
from apps.shops.services import add_side
from tests.unread import NeverRead

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

# Made-up photos: the first bytes of a JPEG, then words that are no picture.
BAG = b"\xff\xd8\xff\xe0" + b"a bag of bran, made up " * 40
BETTER_BAG = b"\xff\xd8\xff\xe0" + b"a better bag of bran, made up " * 40


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def baba(staff_a: StaffMember, side_a: Side, foods_a: Side, give_role: GiveRole) -> StaffMember:
    give_role(staff_a, RoleTemplate.OWNER, None)
    return staff_a


@pytest.fixture
def seller(staff_a2: StaffMember, foods_a: Side, give_role: GiveRole) -> StaffMember:
    # Sells on Vyakula alone: sees Pumba and its photo, with no key to change either.
    give_role(staff_a2, RoleTemplate.SELLER, foods_a)
    return staff_a2


def a_product(shop: Shop, name: str, side: Side) -> Product:
    with shop_context(shop):
        return add_product(
            shop, product_id=uuid.uuid7(), name=name, base_unit="kg", sides=[StartingSide(side)], by=None
        )


@pytest.fixture
def pumba(shop_a: Shop, foods_a: Side) -> Product:
    return a_product(shop_a, "Pumba ya mahindi", foods_a)


@pytest.fixture
def dewormer(shop_a: Shop, side_a: Side) -> Product:
    return a_product(shop_a, "Albendazole 2.5% 1 L", side_a)


def client_for(staff: Any) -> APIClient:
    # The way the office screens call: logged in as this person, at their shop (backend/conftest.py).
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)
    return client


def address(product: Product | uuid.UUID, action: str) -> str:
    pk = product.pk if isinstance(product, Product) else product
    return f"/api/v1/catalog/products/{pk}/{action}/"


def photo_of(product: Product) -> uuid.UUID | None:
    with shop_context(product.shop_id):
        return Product.objects.get(pk=product.pk).photo_id


def send_photo(
    by: StaffMember,
    product: Product,
    content: bytes = BAG,
    *,
    photo: object = None,
    instead_of: object = "now",
    **headers: Any,
) -> Any:
    # As the page sends it: the file's bytes as the whole body, and in the address the id the phone made, and the photo
    # the page showed, if any: the one that shows now, unless a test says otherwise.
    seen = photo_of(product) if instead_of == "now" else instead_of
    asked: dict[str, object] = {"photo": photo or uuid.uuid7()}
    if seen is not None:
        asked["instead_of"] = seen
    return client_for(by).put(
        f"{address(product, 'photo')}?{urlencode(asked)}", data=content, content_type="image/jpeg", **headers
    )


def set_by_hand(product: Product, by: StaffMember, content: bytes = BAG) -> uuid.UUID:
    # A photo set through the service, for the tests of the other routes.
    photo_id = uuid.uuid7()
    with shop_context(product.shop_id):
        set_product_photo(product, photo_id=photo_id, instead_of=photo_of(product), content=content, by=by)
    return photo_id


def test_a_photo_set_through_the_route_shows_on_the_page(baba: StaffMember, pumba: Product) -> None:
    photo_id = uuid.uuid7()

    answer = send_photo(baba, pumba, photo=photo_id)

    assert answer.status_code == 200
    # The page as it is now, so the screen shows the new photo with no second read.
    assert (answer.json()["id"], answer.json()["photo"]) == (str(pumba.pk), str(photo_id))
    assert photo_of(pumba) == photo_id


def test_the_list_and_the_page_carry_the_photo(baba: StaffMember, pumba: Product, dewormer: Product) -> None:
    # Bidhaa's boxes show it small at the left of the name; a box with none shows nothing (Jack, CAT-8: A).
    photo_id = set_by_hand(pumba, baba)
    owner = client_for(baba)

    boxes = {row["name"]: row["photo"] for row in owner.get("/api/v1/catalog/products/").json()["results"]}
    assert boxes == {"Pumba ya mahindi": str(photo_id), "Albendazole 2.5% 1 L": None}
    assert owner.get(f"/api/v1/catalog/products/{pumba.pk}/").json()["photo"] == str(photo_id)


def test_a_photo_nobody_saw_is_refused_and_stays(baba: StaffMember, pumba: Product) -> None:
    shown = set_by_hand(pumba, baba)

    refused = send_photo(baba, pumba, BETTER_BAG, instead_of=None)

    assert (refused.status_code, refused.json()["code"]) == (409, "version_conflict")
    assert photo_of(pumba) == shown


def test_a_seller_neither_sets_nor_takes_off_a_photo(baba: StaffMember, seller: StaffMember, pumba: Product) -> None:
    # She holds no product.manage anywhere: refused before anything sent is read.
    photo_id = set_by_hand(pumba, baba)

    unread: dict[str, Any] = {"wsgi.input": NeverRead(), "CONTENT_LENGTH": str(len(BAG))}
    put = send_photo(seller, pumba, **unread)
    off = client_for(seller).post(address(pumba, "remove-photo"), {"photo": str(photo_id), "reason": "Si yake"})

    assert (put.status_code, off.status_code) == (403, 403)
    assert photo_of(pumba) == photo_id


def test_a_manager_of_one_side_sets_and_takes_off_its_products_photo(
    staff_a2: StaffMember, foods_a: Side, pumba: Product, give_role: GiveRole
) -> None:
    # The Vyakula manager holds product.manage on Vyakula alone, every side Pumba is sold on: the route asks the key on
    # a side at least, as a product has no one side, and the service on every side it is sold on (Jack, CAT-1: B).
    # Asked on the whole shop instead, she would be refused her own side's photo.
    give_role(staff_a2, RoleTemplate.MANAGER, foods_a)
    photo_id = uuid.uuid7()

    put = send_photo(staff_a2, pumba, photo=photo_id)
    off = client_for(staff_a2).post(
        address(pumba, "remove-photo"), {"photo": str(photo_id), "reason": "Ni mfuko mwingine"}, format="json"
    )

    assert (put.status_code, off.status_code) == (200, 200)
    assert photo_of(pumba) is None


def test_a_product_on_a_side_not_seen_is_not_found(seller: StaffMember, dewormer: Product) -> None:
    # The Vyakula seller doesn't see the Dawa dewormer, nor learn it exists (PPL-5): its photo routes answer as for an
    # id no shop has.
    asked = {"photo": str(uuid.uuid7())}
    nowhere = uuid.uuid7()
    seller_client = client_for(seller)

    for product in (dewormer.pk, nowhere):
        got = seller_client.get(f"{address(product, 'photo')}?{urlencode(asked)}")
        assert (got.status_code, got.json()["code"]) == (404, "not_found")


@pytest.mark.parametrize(
    ("length", "status", "code"),
    [
        pytest.param(str(LARGEST_FILE + 1), 400, "attachment.too_big", id="too big"),
        pytest.param("", 411, "attachment.length_required", id="no length"),
    ],
)
def test_a_photo_too_big_or_with_no_length_is_refused_unread(
    baba: StaffMember, pumba: Product, length: str, status: int, code: str
) -> None:
    # The same check as every photo upload (photo_sent): from the request's head, before a byte of the file is read.
    refused = send_photo(baba, pumba, BAG, **{"CONTENT_LENGTH": length, "wsgi.input": NeverRead()})

    assert (refused.status_code, refused.json()["code"]) == (status, code)


def test_an_id_another_shop_holds_is_taken(
    baba: StaffMember, pumba: Product, staff_b: StaffMember, shop_b: Shop
) -> None:
    # Found only by the insert, as the guard hides that row: answered as the id taken, and nothing more (03 §5.4).
    theirs = uuid.uuid7()
    with shop_context(shop_b):
        expect_attachment(
            id=theirs,
            kind=AttachmentKind.STAFF_PHOTO,
            subject=staff_b,
            content_type="image/jpeg",
            size=len(BAG),
            sha256="0" * 64,
            by=staff_b,
        )

    refused = send_photo(baba, pumba, photo=theirs)

    assert (refused.status_code, refused.json()["fields"]) == (400, {"id": ["id.taken"]})
    assert photo_of(pumba) is None


def test_a_photo_taken_off_through_the_route(baba: StaffMember, pumba: Product) -> None:
    photo_id = set_by_hand(pumba, baba)

    answer = client_for(baba).post(
        address(pumba, "remove-photo"), {"photo": str(photo_id), "reason": "Ni mfuko mwingine"}, format="json"
    )

    assert (answer.status_code, answer.json()["photo"]) == (200, None)
    with shop_context(pumba.shop_id):
        assert Attachment.objects.get(pk=photo_id).file_removed_reason == "Ni mfuko mwingine"


def test_taking_a_photo_off_says_why_beside_the_reason(baba: StaffMember, pumba: Product) -> None:
    photo_id = set_by_hand(pumba, baba)

    refused = client_for(baba).post(
        address(pumba, "remove-photo"), {"photo": str(photo_id), "reason": ""}, format="json"
    )

    assert (refused.status_code, refused.json()["fields"]) == (400, {"reason": ["product.reason_required"]})


def test_the_photo_opens_for_whoever_sees_the_product(baba: StaffMember, seller: StaffMember, pumba: Product) -> None:
    # The seller sees Pumba on Bidhaa, so its photo too. Under its own id, the browser may keep it: those bytes never
    # change, and a product's photo is no person's data (CAT-8's default).
    photo_id = set_by_hand(pumba, baba)

    got = client_for(seller).get(f"{address(pumba, 'photo')}?{urlencode({'photo': str(photo_id)})}")

    assert got.status_code == 200
    assert got["Content-Type"] == "image/jpeg"
    assert got["Cache-Control"] == "private, max-age=31536000, immutable"
    assert got["X-Content-Type-Options"] == "nosniff"
    assert got.getvalue() == BAG


def test_with_no_id_the_photo_shown_now_is_never_kept(baba: StaffMember, pumba: Product) -> None:
    # An address with no photo's id may show another photo tomorrow: never kept.
    set_by_hand(pumba, baba)

    got = client_for(baba).get(address(pumba, "photo"))

    assert (got.status_code, got["Cache-Control"]) == (200, "private, no-store")


def test_a_photo_it_no_longer_shows_is_not_found(baba: StaffMember, pumba: Product) -> None:
    # A page read before a newer photo asks for the old one's id: never handed the newer one under the old id, which the
    # browser would keep for a year.
    old = set_by_hand(pumba, baba)
    set_by_hand(pumba, baba, BETTER_BAG)

    got = client_for(baba).get(f"{address(pumba, 'photo')}?{urlencode({'photo': str(old)})}")

    assert (got.status_code, got.json()["code"]) == (404, "attachment.not_found")


def test_a_product_with_no_photo_says_so(baba: StaffMember, pumba: Product) -> None:
    got = client_for(baba).get(address(pumba, "photo"))

    assert (got.status_code, got.json()["code"]) == (404, "attachment.not_found")
