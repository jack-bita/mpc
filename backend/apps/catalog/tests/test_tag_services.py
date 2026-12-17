"""apps/catalog/tests/test_tag_services.py — adding and changing a tag, a product's tags, and who may (02 §6, CAT-1).

A tag is the whole shop's: one list of words serves both sides' searches. So:

    the action                                   product.manage on
    add a tag (Kupe)                             a side at least: a new word changes no product
    change a tag (its name, its synonyms)        every side: it changes how every product carrying it is found
    tag a product, or take a tag off             every side the product is sold on: it is a change to the product

A product's tags travel with it, as CAT-4's form sends them: add_product and change_product take the whole list, and
change_product switches each link on or off to match it, never deleting one (rule 7).

The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on Vyakula alone, the
manager (staff_a2) a Manager on every side, the seller a Seller on Dawa, with no product.manage.
"""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from pytest_django import Settings

from apps.catalog.models import Product, ProductTag, Tag, TagGroup
from apps.catalog.permissions import may_change_tags
from apps.catalog.selectors import tags_of
from apps.catalog.services import StartingSide, add_product, add_tag, change_product, change_tag
from apps.core.models import Change, ChangeOp
from apps.core.permissions import HeldPermissions, RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context, system_context
from apps.people import permissions as people_permissions
from apps.people.models import StaffMember, User
from apps.people.services import add_staff
from apps.shops.models import Shop, Side
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def writer(staff_a: StaffMember, foods_a: Side, give_role: GiveRole) -> StaffMember:
    give_role(staff_a, RoleTemplate.ORDER_WRITER, foods_a)
    return staff_a


@pytest.fixture
def manager(staff_a2: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # The shop has Dawa at least (side_a): a shop with no side refuses every person's tag change (CAT-10's review).
    give_role(staff_a2, RoleTemplate.MANAGER, None)
    return staff_a2


@pytest.fixture
def seller(shop_a: Shop, side_a: Side, give_role: GiveRole) -> StaffMember:
    # A Seller on Dawa: sells, and adds customers, but holds no product.manage anywhere (PPL-3's template).
    user = User.objects.create_user(full_name="Seller Demo")
    with shop_context(shop_a):
        staff = add_staff(shop=shop_a, user=user, display_name="Seller A", by=None)
    give_role(staff, RoleTemplate.SELLER, side_a)
    return staff


def _tag(shop: Shop, by: StaffMember | None, name: str, group: str = TagGroup.ANIMAL, *synonyms: str) -> Tag:
    with shop_context(shop):
        return add_tag(shop, tag_id=uuid.uuid7(), group=group, name=name, synonyms=list(synonyms), by=by)


def _add(shop: Shop, by: StaffMember | None, sides: list[Side], tags: list[Tag], name: str) -> Product:
    with shop_context(shop):
        return add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side) for side in sides],
            tags=tags,
            by=by,
        )


def _retag(product: Product, tags: list[Tag], by: StaffMember | None) -> Product:
    # change_product with only the tags new: every other field as it is.
    with shop_context(product.shop_id):
        fresh = Product.objects.get(pk=product.pk)
        return change_product(
            fresh,
            version=fresh.version,
            name=fresh.name,
            other_names=fresh.other_names,
            base_unit=fresh.base_unit_id,
            barcodes=fresh.barcodes,
            tracks_batches=fresh.tracks_batches,
            prescription_only=fresh.prescription_only,
            tags=tags,
            by=by,
        )


def _names(product: Product) -> list[str]:
    with shop_context(product.shop_id):
        return sorted(tag.name for tag in tags_of(product))


def test_new_tag_needs_the_code_on_a_side(shop_a: Shop, writer: StaffMember, seller: StaffMember) -> None:
    # A new word changes no product: the writer, with the key on Vyakula alone, may add one. The seller holds it
    # nowhere.
    kupe = _tag(shop_a, writer, " Kupe ", TagGroup.USE, "ticks", " Ticks", "")

    assert (kupe.name, kupe.synonyms, kupe.created_by_id) == ("Kupe", ["ticks"], writer.pk)
    with pytest.raises(PermissionDenied):
        _tag(shop_a, seller, "Kuku")


def test_add_tag_refuses_a_name_its_group_has(shop_a: Shop, manager: StaffMember) -> None:
    # The table's rule, answered with its code beside the box (full_clean), before the database's.
    _tag(shop_a, manager, "Ng'ombe")

    with pytest.raises(ValidationError) as refused:
        _tag(shop_a, manager, "NG'OMBE")

    assert {e.code for errors in refused.value.error_dict.values() for e in errors} == {"tag.name_taken"}


def test_changing_a_tag_needs_the_code_on_every_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # A new synonym changes how every product carrying the tag is found, on both sides: the writer on Vyakula alone may
    # not; the manager, on every side, may.
    kupe = _tag(shop_a, writer, "Kupe", TagGroup.USE)

    with shop_context(shop_a):
        with pytest.raises(PermissionDenied):
            change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks"], by=writer)
        changed = change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks", " Ticks "], by=manager)

    assert (changed.synonyms, changed.version, changed.updated_by_id) == (["ticks"], 2, manager.pk)


def test_a_key_given_on_each_side_by_two_roles_changes_a_tag(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember, give_role: GiveRole
) -> None:
    # The writer writes orders on both sides, by two roles, one given on Dawa and one on Vyakula, never one "on every
    # side". Side by side they hold product.manage on each, so they may change a tag, and tag the lick both sides sell,
    # as the manager may. A whole-shop check would count only keys given on every side, refuse them, and turn this red.
    give_role(writer, RoleTemplate.ORDER_WRITER, side_a)
    kupe = _tag(shop_a, manager, "Kupe", TagGroup.USE)
    lick = _add(shop_a, manager, [side_a, foods_a], [], "Chumvi ya ng'ombe")

    with shop_context(shop_a):
        changed = change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks"], by=writer)

    assert changed.synonyms == ["ticks"]
    assert _names(_retag(lick, [changed], writer)) == ["Kupe"]


def test_a_tag_change_from_a_job_asks_only_its_own_shops_sides(
    shop_a: Shop, side_a: Side, foods_a: Side, side_b: Side, manager: StaffMember
) -> None:
    # A nightly job or a command opens every shop (system_context(), 03 §5.11), where a plain read of the sides sees
    # shop B's Pembejeo too. Asking the manager's key there would be a bug, refused as one (ShopMismatch): the tag is
    # shop A's, so only shop A's sides are asked.
    kupe = _tag(shop_a, manager, "Kupe", TagGroup.USE)

    with system_context():
        changed = change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks"], by=manager)

    assert changed.synonyms == ["ticks"]


def test_a_tag_change_reads_the_keys_once(
    monkeypatch: pytest.MonkeyPatch, shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember
) -> None:
    # The key on each side of the shop, from one read of the person's keys, not one per side.
    kupe = _tag(shop_a, manager, "Kupe", TagGroup.USE)
    reads: list[object] = []
    read = people_permissions._read_permissions

    def counted(*args: Any, **kwargs: Any) -> HeldPermissions:
        reads.append(args[0])
        return read(*args, **kwargs)

    monkeypatch.setattr(people_permissions, "_read_permissions", counted)

    with shop_context(shop_a):
        change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks"], by=manager)

    assert len(reads) == 1


def test_a_product_starts_with_its_tags(shop_a: Shop, foods_a: Side, writer: StaffMember) -> None:
    cattle = _tag(shop_a, writer, "Ng'ombe")
    minerals = _tag(shop_a, writer, "Madini", TagGroup.TYPE)

    lick = _add(shop_a, writer, [foods_a], [cattle, minerals, cattle], "Chumvi ya ng'ombe")

    # Named twice, carried once: one link per product and tag.
    assert _names(lick) == ["Madini", "Ng'ombe"]


def test_tagging_is_a_change_to_the_product(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Jack's B: a tag on the lick changes how Dawa's counter finds it too, so the writer on Vyakula alone may not tag
    # it; Vyakula's pumba is theirs to tag.
    cattle = _tag(shop_a, writer, "Ng'ombe")
    lick = _add(shop_a, manager, [side_a, foods_a], [], "Chumvi ya ng'ombe")
    pumba = _add(shop_a, writer, [foods_a], [], "Pumba")

    with pytest.raises(PermissionDenied):
        _retag(lick, [cattle], writer)
    with pytest.raises(PermissionDenied):
        _add(shop_a, writer, [side_a], [cattle], "Dawa ya minyoo")

    assert _names(_retag(pumba, [cattle], writer)) == ["Ng'ombe"]


def test_removed_tag_switched_off_not_deleted(shop_a: Shop, foods_a: Side, writer: StaffMember) -> None:
    # Rule 7: taken off, the link stays, switched off, with who and when in its history; put back, the same link is
    # switched on, never a second one.
    cattle = _tag(shop_a, writer, "Ng'ombe")
    minerals = _tag(shop_a, writer, "Madini", TagGroup.TYPE)
    lick = _add(shop_a, writer, [foods_a], [cattle, minerals], "Chumvi ya ng'ombe")

    _retag(lick, [minerals], writer)
    with shop_context(shop_a):
        off = ProductTag.objects.get(product=lick, tag=cattle)
    assert (_names(lick), off.is_on, off.version, off.updated_by_id) == (["Madini"], False, 2, writer.pk)

    _retag(lick, [minerals, cattle], writer)
    with shop_context(shop_a):
        assert ProductTag.objects.filter(product=lick).count() == 2
    assert _names(lick) == ["Madini", "Ng'ombe"]


def test_tags_stay_in_one_shop(shop_a: Shop, shop_b: Shop, foods_a: Side, writer: StaffMember) -> None:
    # T1: shop B's tag on shop A's product is a bug in the calling code: a server error, before anything is written.
    with shop_context(shop_b):
        theirs = add_tag(shop_b, tag_id=uuid.uuid7(), group=TagGroup.ANIMAL, name="Kuku", by=None)

    with pytest.raises(ShopMismatch):
        _add(shop_a, writer, [foods_a], [theirs], "Pumba")
    with shop_context(shop_a):
        assert not Product.objects.exists()


def test_tag_saves_recorded_for_the_laptops(shop_a: Shop, foods_a: Side, writer: StaffMember) -> None:
    # Each tag and link saved gets a line in the shop's change log, so the laptops' search (CAT-6, CAT-7) gets them.
    cattle = _tag(shop_a, writer, "Ng'ombe")
    pumba = _add(shop_a, writer, [foods_a], [cattle], "Pumba")
    _retag(pumba, [], writer)

    with shop_context(shop_a):
        catalog = Change.objects.filter(entity__in=["tag", "product_tag"]).order_by("seq")
        lines = list(catalog.values_list("entity", "op"))
    assert lines == [("tag", ChangeOp.UPSERT), ("product_tag", ChangeOp.UPSERT), ("product_tag", ChangeOp.UPSERT)]


def test_on_the_demo_the_seeds_lebo_stay_as_made(shop_a: Shop, manager: StaffMember, settings: Settings) -> None:
    # CAT-10 (demo.tags_fixed): every visitor is Meneja, with product.manage on every side, and one who renamed the
    # seed's Kupe "xxx" would spoil the search for every other visitor until the morning's seed. The seed's tags are
    # the system's, with no one named as their adder. Refused, the tag stays as it was.
    settings.DEMO_SEED = True
    kupe = _tag(shop_a, None, "Kupe", TagGroup.USE, "ticks")

    with shop_context(shop_a), pytest.raises(ValidationError) as refused:
        change_tag(kupe, version=kupe.version, name="xxx", synonyms=[], by=manager)

    assert [e.code for e in refused.value.error_list] == ["demo.tags_fixed"]
    with shop_context(shop_a):
        assert Tag.objects.values_list("name", "synonyms", "version").get(pk=kupe.pk) == ("Kupe", ["ticks"], 1)


def test_a_visitors_own_lebo_changes_on_the_demo(shop_a: Shop, manager: StaffMember, settings: Settings) -> None:
    # A visitor's own tag, and adding one, are theirs to try: that is what the demo is for.
    settings.DEMO_SEED = True
    nguruwe = _tag(shop_a, manager, "Nguruwe", TagGroup.ANIMAL, "pig")

    with shop_context(shop_a):
        changed = change_tag(nguruwe, version=nguruwe.version, name="Nguruwe", synonyms=["pig", "pigs"], by=manager)

    assert changed.synonyms == ["pig", "pigs"]


def test_a_tag_changed_by_a_person_of_another_shop_is_a_bug(
    shop_a: Shop, manager: StaffMember, staff_b: StaffMember
) -> None:
    # T1: shop B's person on shop A's tag is a bug in the calling code, never a person's mistake: a server error,
    # before anything is read or written, as add_tag refuses it.
    kupe = _tag(shop_a, manager, "Kupe", TagGroup.USE)

    with shop_context(shop_a), pytest.raises(ShopMismatch):
        change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks"], by=staff_b)


def test_a_taken_name_is_said_beside_the_name(shop_a: Shop, manager: StaffMember) -> None:
    # CAT-10: the rule is over the name in small letters, an expression, so Django files its refusal for the whole row;
    # Lebo za duka's Sheet shows it beside Jina instead, for an add and for a rename alike (Tag.validate_constraints).
    _tag(shop_a, manager, "Kupe", TagGroup.USE)
    minyoo = _tag(shop_a, manager, "Minyoo", TagGroup.USE)

    with pytest.raises(ValidationError) as added:
        _tag(shop_a, manager, "KUPE", TagGroup.USE)
    with shop_context(shop_a), pytest.raises(ValidationError) as renamed:
        change_tag(minyoo, version=minyoo.version, name="kupe", synonyms=[], by=manager)

    for refused in (added, renamed):
        assert {field: [e.code for e in errors] for field, errors in refused.value.error_dict.items()} == {
            "name": ["tag.name_taken"]
        }


def test_two_adds_of_one_name_at_once_answer_name_taken(
    shop_a: Shop, manager: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CAT-10 (CAT-4's race note): two people add Nguruwe at the same second; each asks whether the name is free before
    # the other has saved, so both find it free, and the table's rule refuses the second. Shown by letting the second
    # skip the check. Said beside the name, never as a server error, and nothing is added.
    _tag(shop_a, manager, "Nguruwe")
    monkeypatch.setattr(Tag, "validate_constraints", lambda self, exclude=None: None)

    with pytest.raises(ValidationError) as refused:
        _tag(shop_a, manager, "NGURUWE")

    assert [error.code for error in refused.value.error_dict["name"]] == ["tag.name_taken"]
    with shop_context(shop_a):
        assert Tag.objects.count() == 1


def test_two_renames_of_one_name_at_once_answer_name_taken(
    shop_a: Shop, manager: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The same race for a rename: Minyoo renamed Kupe while Kupe is added. The tag is left as it was.
    _tag(shop_a, manager, "Kupe", TagGroup.USE)
    minyoo = _tag(shop_a, manager, "Minyoo", TagGroup.USE)
    monkeypatch.setattr(Tag, "validate_constraints", lambda self, exclude=None: None)

    with shop_context(shop_a), pytest.raises(ValidationError) as refused:
        change_tag(minyoo, version=minyoo.version, name="Kupe", synonyms=[], by=manager)

    assert [error.code for error in refused.value.error_dict["name"]] == ["tag.name_taken"]
    with shop_context(shop_a):
        assert Tag.objects.values_list("name", "version").get(pk=minyoo.pk) == ("Minyoo", 1)


def test_a_tag_change_in_a_shop_with_no_sides_is_refused(shop_a: Shop, staff_a: StaffMember) -> None:
    # CAT-10's review: "every side of none" asks nobody's key, an open door, so a person changing a tag of a shop with
    # no side yet is refused instead, as a product sold on no side is (require_on_every_side, ADR-0022: fail closed).
    # The page says the same, never a Badilisha the server would refuse. The system, which sets a shop up, still may.
    kupe = _tag(shop_a, None, "Kupe", TagGroup.USE)

    with shop_context(shop_a), pytest.raises(PermissionDenied):
        change_tag(kupe, version=kupe.version, name="Kupee", synonyms=[], by=staff_a)
    with shop_context(shop_a):
        assert not may_change_tags(staff_a, shop_a.pk)
        assert change_tag(kupe, version=kupe.version, name="Kupe", synonyms=["ticks"], by=None).version == 2
