"""apps/catalog/tests/test_product_photo.py — a product's photo (CAT-8): the row that names it, who may set it, and who
may open it.

A product shows one photo, set on its page in the office: Pumba ya mahindi's bag. `Product.photo` links to its
`Attachment`, of the kind `product_photo` (apps/control/models.py). Pumba's row, as its photo is set, changed and taken
off:

    photo      what happened
    (none)     added: its box on Bidhaa shows no picture
    0193…a1    Meneja took a photo of the bag
    0193…b2    he chose a better one from his gallery: the first one's file is gone, its row stays
    (none)     taken off, with a reason

Who may is the product's own rule (Jack, CAT-1: B; CAT-8): `product.manage` on every side it is sold on, as Badilisha
asks. A product is sold on sides, and someone who sees none of its sides must not learn it exists (PPL-5), so its photo
opens only through the product's own route, which asks its sides: the office's general file route (CTRL-3), which asks
no side, refuses it.

The shop: shop A with Dawa (side_a) and Vyakula (foods_a). Baba (staff_a) holds every key; the writer (staff_a2) is an
Order writer on Vyakula alone. A file is deleted once its row's change is committed, so the tests run the after-commit
step themselves (django_capture_on_commit_callbacks), as a test's transaction never commits. Fake data only: the repo is
public (03 §10).
"""

import hashlib
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any, Literal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.db.models import Model
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.catalog.services import (
    StartingSide,
    add_product,
    archive_product,
    remove_product_photo,
    set_product_photo,
)
from apps.control.models import (
    LARGEST_FILE,
    Attachment,
    AttachmentKind,
    AttachmentType,
    EditEvent,
    attachment_file_name,
)
from apps.control.services import adding_attachment
from apps.core.editing import VersionConflict
from apps.core.models import ChangeOp
from apps.core.permissions import RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side
from apps.shops.services import add_side
from tests.change_log import lines_written

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]
# pytest-django's fixture: runs the after-commit steps a block registered, as a real commit would.
CommitSteps = Callable[..., AbstractContextManager[list[Callable[[], Any]]]]

# Made-up photos: the first bytes of a JPEG, then words that are no picture. The server knows a photo by its first
# bytes (CTRL-3).
BAG = b"\xff\xd8\xff\xe0" + b"a bag of bran, made up " * 40
BETTER_BAG = b"\xff\xd8\xff\xe0" + b"a better bag of bran, made up " * 40
PNG = b"\x89PNG\r\n\x1a\n" + b"a picture of another kind"


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    # Shop A's second side, beside side_a (Dawa), made the way the app makes one (SHOP-2).
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def baba(staff_a: StaffMember, side_a: Side, foods_a: Side, give_role: GiveRole) -> StaffMember:
    # The owner: every key on every side.
    give_role(staff_a, RoleTemplate.OWNER, None)
    return staff_a


@pytest.fixture
def writer(staff_a2: StaffMember, foods_a: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone, as PPL-3's template gives them products and prices.
    give_role(staff_a2, RoleTemplate.ORDER_WRITER, foods_a)
    return staff_a2


def a_product(shop: Any, name: str, sides: list[Side], *, by: StaffMember | None = None) -> Product:
    with shop_context(shop):
        return add_product(
            shop, product_id=uuid.uuid7(), name=name, base_unit="kg", sides=[StartingSide(s) for s in sides], by=by
        )


@pytest.fixture
def pumba(shop_a: Model, foods_a: Side) -> Product:
    # Sold on Vyakula alone.
    return a_product(shop_a, "Pumba ya mahindi", [foods_a])


@pytest.fixture
def lick(shop_a: Model, side_a: Side, foods_a: Side) -> Product:
    # The mineral lick both sides sell.
    return a_product(shop_a, "Chumvi ya madini", [side_a, foods_a])


def set_photo(
    product: Product,
    *,
    by: StaffMember | None,
    content: bytes = BAG,
    photo_id: uuid.UUID | None = None,
    instead_of: uuid.UUID | None | Literal["now"] = "now",
) -> uuid.UUID:
    # The photo set as the office's route sets it, with the id the phone made, and the photo its page showed: the one
    # that shows now, as on a page just read, unless a test says otherwise.
    photo_id = photo_id or uuid.uuid7()
    seen = photo_of(product) if instead_of == "now" else instead_of
    with shop_context(product.shop_id):
        set_product_photo(product, photo_id=photo_id, instead_of=seen, content=content, by=by)
    return photo_id


def take_off(product: Product, *, by: StaffMember | None, reason: str = "Si picha yake", photo_id: Any = "now") -> None:
    seen = photo_of(product) if photo_id == "now" else photo_id
    with shop_context(product.shop_id):
        remove_product_photo(product, photo_id=seen, reason=reason, by=by)


def photo_of(product: Product) -> uuid.UUID | None:
    # Which photo the product shows, read again.
    with shop_context(product.shop_id):
        return Product.objects.get(pk=product.pk).photo_id


def row_of(product: Product, photo_id: uuid.UUID) -> Attachment:
    with shop_context(product.shop_id):
        return Attachment.objects.get(pk=photo_id)


def stored_bytes(row: Attachment) -> bytes | None:
    # The photo's file as the storage holds it, by its own fixed name; None once it is gone.
    name = attachment_file_name(row, "")
    with shop_context(row.shop_id):
        if not default_storage.exists(name):
            return None
        with default_storage.open(name) as file:
            return bytes(file.read())


def code_of(refused: pytest.ExceptionInfo[ValidationError], field: str | None = None) -> str:
    # A refusal's one code, about the whole photo or filed under `field`.
    errors = refused.value.error_dict[field] if field else refused.value.error_list
    [problem] = errors
    return str(problem.code)


def client_for(staff: Any) -> APIClient:
    # The way the office screens call: logged in as this person, at their shop (backend/conftest.py).
    client = APIClient()
    client.force_authenticate(user=staff.user, token=staff)
    return client


def test_a_product_starts_with_no_photo(pumba: Product) -> None:
    # Every product added before CAT-8, and every one added since, shows none until someone sets one: its box on Bidhaa
    # shows no picture (Jack, CAT-3: A).
    assert pumba.photo is None


def test_the_first_photo_shows_on_the_product(pumba: Product, baba: StaffMember) -> None:
    photo_id = set_photo(pumba, by=baba)

    assert photo_of(pumba) == photo_id
    row = row_of(pumba, photo_id)
    # Pinned to this very product, added by whoever set it, on an office screen: no laptop took it (X3).
    assert (row.kind, row.subject_type, row.subject_id) == (AttachmentKind.PRODUCT_PHOTO, "product", pumba.pk)
    assert (row.created_by_id, row.device_id) == (baba.pk, None)
    # The label is the server's own, worked out from the bytes that came, so no page can say one thing and send another.
    assert (row.content_type, row.size, row.sha256) == (AttachmentType.JPEG, len(BAG), hashlib.sha256(BAG).hexdigest())
    assert stored_bytes(row) == BAG


def test_a_photo_leaves_the_products_version_as_it_is(pumba: Product, baba: StaffMember) -> None:
    # A Badilisha half-typed on another screen still saves after a photo is set (CAT-8, as a worker's, PPL-10).
    set_photo(pumba, by=baba)

    with shop_context(pumba.shop_id):
        assert Product.objects.get(pk=pumba.pk).version == pumba.version


def test_a_new_photo_takes_the_old_ones_place(
    pumba: Product, baba: StaffMember, writer: StaffMember, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    # Two people, so that a row that named one of them for both would show.
    first = set_photo(pumba, by=writer)
    with django_capture_on_commit_callbacks(execute=True):
        second = set_photo(pumba, by=baba, content=BETTER_BAG)

    assert photo_of(pumba) == second
    assert stored_bytes(row_of(pumba, second)) == BETTER_BAG
    # The old one's file is gone, as nothing shows it any more; its row stays (rule 7), with who and when, and why as a
    # code: the system has no words of its own (ADR-0040).
    old = row_of(pumba, first)
    assert old.file_state == "removed"
    assert (old.created_by_id, old.file_removed_by_id) == (writer.pk, baba.pk)
    assert old.file_removed_reason == "product.photo_replaced"
    assert stored_bytes(old) is None


def test_the_same_photo_sent_twice_is_one_photo(
    pumba: Product, baba: StaffMember, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    # Meneja's phone lost the answer on the way, and sends the same photo again with the same id (ADR-0007).
    photo_id = set_photo(pumba, by=baba)
    with django_capture_on_commit_callbacks(execute=True):
        set_photo(pumba, by=baba, photo_id=photo_id, instead_of=None)

    assert photo_of(pumba) == photo_id
    with shop_context(pumba.shop_id):
        [row] = Attachment.objects.all()
    # Still kept: the photo never takes its own place, which would delete its own file.
    assert stored_bytes(row) == BAG


def test_an_old_photo_sent_again_never_comes_back(
    pumba: Product, baba: StaffMember, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    # A copy of the first photo, held up on a slow network, arrives after a better one took its place.
    first = set_photo(pumba, by=baba)
    with django_capture_on_commit_callbacks(execute=True):
        second = set_photo(pumba, by=baba, content=BETTER_BAG)
        set_photo(pumba, by=baba, photo_id=first, instead_of=None)

    assert photo_of(pumba) == second
    assert row_of(pumba, first).file_state == "removed"


def test_a_photo_nobody_saw_is_never_replaced(pumba: Product, baba: StaffMember, writer: StaffMember) -> None:
    # Baba's page still showed no photo, while the writer had set one: his would delete hers for good, unseen.
    shown = set_photo(pumba, by=writer)

    with pytest.raises(VersionConflict):
        set_photo(pumba, by=baba, instead_of=None)
    assert photo_of(pumba) == shown


def test_an_id_of_another_record_is_taken(shop_a: Model, pumba: Product, lick: Product, baba: StaffMember) -> None:
    # An id the shop already holds for another product's photo: never shown as Pumba's, and the answer says nothing of
    # that row.
    lick_photo = set_photo(lick, by=baba)

    with pytest.raises(ValidationError) as refused:
        set_photo(pumba, by=baba, photo_id=lick_photo)
    assert code_of(refused, "id") == "id.taken"
    assert photo_of(pumba) is None


@pytest.mark.parametrize(
    ("content", "code"),
    [(b"\xff\xd8\xff" + b"x" * LARGEST_FILE, "attachment.too_big"), (PNG, "attachment.not_an_image")],
    ids=["too-big", "png"],
)
def test_a_file_that_is_no_photo_is_refused(pumba: Product, baba: StaffMember, content: bytes, code: str) -> None:
    # The checks every photo meets (CTRL-3), and nothing is kept: not the file, not its row.
    with pytest.raises(ValidationError) as refused:
        set_photo(pumba, by=baba, content=content)

    assert code_of(refused) == code
    assert photo_of(pumba) is None
    with shop_context(pumba.shop_id):
        assert not Attachment.objects.exists()


def test_a_photo_taken_off_keeps_its_row(
    pumba: Product, baba: StaffMember, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    photo_id = set_photo(pumba, by=baba)
    with django_capture_on_commit_callbacks(execute=True):
        take_off(pumba, by=baba, reason="Ni picha ya mfuko mwingine")

    assert photo_of(pumba) is None
    row = row_of(pumba, photo_id)
    assert (row.file_state, row.file_removed_by_id, row.file_removed_reason) == (
        "removed",
        baba.pk,
        "Ni picha ya mfuko mwingine",
    )
    assert stored_bytes(row) is None


def test_taking_a_photo_off_needs_a_reason(pumba: Product, baba: StaffMember) -> None:
    # T3: why, beside the reason's box, as a product's stop asks (CAT-9); spaces alone say nothing.
    photo_id = set_photo(pumba, by=baba)

    with pytest.raises(ValidationError) as refused:
        take_off(pumba, by=baba, reason="   ")
    assert code_of(refused, "reason") == "product.reason_required"
    assert photo_of(pumba) == photo_id


def test_nothing_to_take_off_changes_nothing(pumba: Product, baba: StaffMember) -> None:
    # Two people took it off at once: the second finds what he wanted done.
    with lines_written(pumba.shop_id) as lines:
        take_off(pumba, by=baba, photo_id=uuid.uuid7())

    assert photo_of(pumba) is None
    assert lines == []


def test_a_late_removal_never_takes_off_a_newer_photo(pumba: Product, baba: StaffMember, writer: StaffMember) -> None:
    # Baba's Ondoa picha named the first photo; the writer had set a better one meanwhile. Its file would be gone for
    # good, unseen.
    first = set_photo(pumba, by=baba)
    newer = set_photo(pumba, by=writer, content=BETTER_BAG)

    with pytest.raises(VersionConflict):
        take_off(pumba, by=baba, photo_id=first)
    assert photo_of(pumba) == newer


def test_the_key_on_every_side_it_is_sold_on(pumba: Product, lick: Product, writer: StaffMember) -> None:
    # The writer holds product.manage on Vyakula alone: Pumba, sold there, is his to photograph; the lick both sides
    # sell is not, as Badilisha's rule (CAT-9).
    set_photo(pumba, by=writer)
    assert photo_of(pumba) is not None

    with pytest.raises(PermissionDenied):
        set_photo(lick, by=writer)
    assert photo_of(lick) is None


def test_a_seller_neither_sets_nor_takes_off_a_photo(
    pumba: Product, baba: StaffMember, staff_a2: StaffMember, foods_a: Side, give_role: GiveRole
) -> None:
    # A seller sees the photo at the counter and on Bidhaa, with no button (Jack, CAT-8).
    give_role(staff_a2, RoleTemplate.SELLER, foods_a)
    set_photo(pumba, by=baba)

    with pytest.raises(PermissionDenied):
        set_photo(pumba, by=staff_a2)
    with pytest.raises(PermissionDenied):
        take_off(pumba, by=staff_a2)


def test_a_stopped_product_gets_no_photo(pumba: Product, baba: StaffMember) -> None:
    # Out of the lists: bring it back first, as for any change (CAT-9).
    photo_id = set_photo(pumba, by=baba)
    with shop_context(pumba.shop_id):
        archive_product(pumba, version=pumba.version, reason="Haiuzwi tena", by=baba)

    for change in (lambda: set_photo(pumba, by=baba), lambda: take_off(pumba, by=baba)):
        with pytest.raises(ValidationError) as refused:
            change()
        assert code_of(refused) == "product.archived"
    assert photo_of(pumba) == photo_id


def test_a_photo_sent_again_after_a_stop_is_the_same_photo(
    pumba: Product, baba: StaffMember, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    # Meneja's phone lost the answer to Pumba's photo, and Baba stopped Pumba meanwhile. The copy sent again is the
    # photo already kept, so it is answered as the first was, never "stopped": the photo was saved (ADR-0007).
    photo_id = set_photo(pumba, by=baba)
    with shop_context(pumba.shop_id):
        archive_product(pumba, version=pumba.version, reason="Haiuzwi tena", by=baba)

    with django_capture_on_commit_callbacks(execute=True):
        set_photo(pumba, by=baba, photo_id=photo_id, instead_of=None)

    assert photo_of(pumba) == photo_id
    assert stored_bytes(row_of(pumba, photo_id)) == BAG


def test_no_photo_is_kept_on_the_demo(
    shop_a: Model, pumba: Product, baba: StaffMember, foods_a: Side, settings: Settings
) -> None:
    # Every visitor there is Meneja, so a photo one saves would show to every visitor after, whatever is in it (Jack,
    # CAT-8: A). Refused for the seed's products and a visitor's own alike, and nothing is kept: not the file, not its
    # row.
    settings.DEMO_SEED = True
    visitors = a_product(shop_a, "Sabuni", [foods_a], by=baba)

    for product in (pumba, visitors):
        with pytest.raises(ValidationError) as refused:
            set_photo(product, by=baba)
        assert code_of(refused) == "demo.product_photos_fixed"
        assert photo_of(product) is None
    with shop_context(shop_a):
        assert not Attachment.objects.exists()


def test_no_photo_is_taken_off_on_the_demo(
    pumba: Product, baba: StaffMember, settings: Settings, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    # The seed's drawn photo of Pumba: a visitor's Ondoa picha would take it away from every visitor after, until the
    # next morning's seed. Refused, and the photo and its file stay.
    settings.DEMO_SEED = True
    drawn = set_photo(pumba, by=None)

    with pytest.raises(ValidationError) as refused, django_capture_on_commit_callbacks(execute=True):
        take_off(pumba, by=baba)

    assert code_of(refused) == "demo.product_photos_fixed"
    assert photo_of(pumba) == drawn
    assert stored_bytes(row_of(pumba, drawn)) == BAG


def test_the_seed_sets_its_photos_on_the_demo(pumba: Product, settings: Settings) -> None:
    # The seed's drawn photos (Jack, CAT-8: A) are set by the system, with no one named, as its products are added.
    settings.DEMO_SEED = True
    photo_id = set_photo(pumba, by=None)

    assert photo_of(pumba) == photo_id
    assert row_of(pumba, photo_id).created_by_id is None


def test_each_change_names_the_product_in_the_change_log(
    pumba: Product, baba: StaffMember, django_capture_on_commit_callbacks: CommitSteps
) -> None:
    # The laptops' copy of the catalog (CAT-6) hears of every change to a product, as of a rename.
    with lines_written(pumba.shop_id) as lines, django_capture_on_commit_callbacks(execute=True):
        set_photo(pumba, by=baba)
        set_photo(pumba, by=baba, content=BETTER_BAG)
        take_off(pumba, by=baba)

    assert lines == [("product", pumba.pk, ChangeOp.UPSERT)] * 3


def test_a_photo_change_is_kept_in_the_edit_history(pumba: Product, baba: StaffMember) -> None:
    # A photo has no audit line of its own: the edit history says who changed it (ADR-0036), naming the person even
    # outside a visit.
    photo_id = set_photo(pumba, by=baba)

    with shop_context(pumba.shop_id):
        edits = list(EditEvent.objects.filter(subject_type="product", subject_id=pumba.pk))
    assert [(edit.created_by_id, edit.before, edit.after) for edit in edits] == [
        (baba.pk, {"photo_id": None}, {"photo_id": str(photo_id)})
    ]


def test_a_person_of_another_shop_is_a_bug(pumba: Product, staff_b: StaffMember) -> None:
    # T1: the calling code's mistake, never a person's: a server error, before anything is read.
    with pytest.raises(ShopMismatch):
        set_photo(pumba, by=staff_b, instead_of=None)
    with pytest.raises(ShopMismatch):
        take_off(pumba, by=staff_b, photo_id=None)


@pytest.mark.parametrize("change", [set_product_photo, remove_product_photo], ids=["set", "remove"])
def test_another_shop_open_is_a_bug(pumba: Product, shop_b: Shop, change: Callable[..., Product]) -> None:
    # T1: Pumba's photo changed while shop B is open, by the system: the calling code's mistake, said as one (ADR-0022),
    # never "no such product", which would send whoever reads the error looking for a product that is there.
    asks: dict[str, Any] = {"photo_id": uuid.uuid7(), "by": None}
    asks |= {"instead_of": None, "content": BAG} if change is set_product_photo else {"reason": "Si picha yake"}
    with shop_context(shop_b), pytest.raises(ShopMismatch):
        change(pumba, **asks)
    assert photo_of(pumba) is None


def test_a_product_photo_never_opens_through_the_general_file_route(baba: StaffMember, pumba: Product) -> None:
    # Even for the owner, who sees every side: the general route asks no side, so it never hands one out, and the
    # answer says nothing of the photo, as for anyone without a kind's key (CTRL-3).
    with (
        shop_context(pumba.shop_id),
        adding_attachment(id=uuid.uuid7(), kind=AttachmentKind.PRODUCT_PHOTO, subject=pumba, content=BAG, by=baba) as p,
    ):
        Product.objects.filter(pk=pumba.pk).update(photo=p)

    answer = client_for(baba).get(f"/api/v1/control/attachments/{p.pk}/file/")

    assert answer.status_code == 403
    assert answer.json()["code"] == "permission_denied"
