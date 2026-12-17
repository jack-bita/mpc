"""apps/catalog/tests/test_product_services.py — adding, changing and archiving a product, and who may (02 §6, CAT-1).

`product.manage` is checked on the product's sides, never on the whole shop (Jack, CAT-1: B):

    Order writer on Vyakula only               may?
    add a Vyakula product                      yes   the key on every side it starts on
    add a Dawa product, or one on both         no
    rename the mineral lick (both sides)       no    the key on every side it is sold on
    archive it, or bring it back               no
    change its Vyakula row (shelf, reorder)    yes   the key on that side alone
    put a Dawa product on Vyakula too          yes   the key on the new side

The shop: shop A with Dawa (side_a) and Vyakula (foods_a); the writer (staff_a) is an Order writer on Vyakula alone, the
manager (staff_a2) a Manager on every side. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).
"""

import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from pytest_django import Settings

from apps.catalog.models import Product, ProductSide, ProductStatus
from apps.catalog.selectors import tags_of
from apps.catalog.services import (
    StartingSide,
    add_product,
    archive_product,
    bring_back_product,
    change_product,
    change_product_side,
    put_on_side,
)
from apps.control.models import AuditAction, AuditEvent
from apps.core.editing import VersionConflict
from apps.core.models import Change, ChangeOp
from apps.core.permissions import HeldPermissions, RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people import permissions as people_permissions
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products, as a shop would type them.
LICK = "Chumvi ya ng'ombe"

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    # Shop A's second side, beside side_a (Dawa), made the way the app makes one (SHOP-2).
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def writer(staff_a: StaffMember, foods_a: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone, as PPL-3's template gives them products and prices.
    give_role(staff_a, RoleTemplate.ORDER_WRITER, foods_a)
    return staff_a


@pytest.fixture
def manager(staff_a2: StaffMember, give_role: GiveRole) -> StaffMember:
    give_role(staff_a2, RoleTemplate.MANAGER, None)
    return staff_a2


def _add(shop: Shop, by: StaffMember | None, *sides: Side, name: str = LICK) -> Product:
    # A product of `shop` in kg, on the sides given, each with no shelf label and no reminder.
    with shop_context(shop):
        return add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side) for side in sides],
            by=by,
        )


def _rename(product: Product, name: str, by: StaffMember | None) -> Product:
    # change_product with only the name new: every other field, and the tags, as they are.
    with shop_context(product.shop_id):
        fresh = Product.objects.get(pk=product.pk)
        return change_product(
            fresh,
            version=fresh.version,
            name=name,
            other_names=fresh.other_names,
            base_unit=fresh.base_unit_id,
            barcodes=fresh.barcodes,
            tracks_batches=fresh.tracks_batches,
            prescription_only=fresh.prescription_only,
            tags=tags_of(fresh),
            by=by,
        )


def _row(product: Product, side: Side) -> ProductSide:
    with shop_context(product.shop_id):
        return ProductSide.objects.get(product=product, side=side)


def _set_row(row: ProductSide, by: StaffMember | None, **changes: object) -> ProductSide:
    # change_product_side with the changes given, every other field as it is.
    fields: dict[str, object] = {
        "sold_here": row.sold_here,
        "shelf_label": row.shelf_label,
        "reorder_level": row.reorder_level,
        "reorder_qty": row.reorder_qty,
        **changes,
    }
    with shop_context(row.shop_id):
        return change_product_side(row, version=row.version, by=by, **fields)  # type: ignore[arg-type]


def _put_on(product: Product, side: Side, by: StaffMember | None) -> ProductSide:
    with shop_context(product.shop_id):
        return put_on_side(product, side, row_id=uuid.uuid7(), by=by)


def _archive(product: Product, by: StaffMember | None, reason: str = "Haiuzwi tena") -> Product:
    with shop_context(product.shop_id):
        fresh = Product.objects.get(pk=product.pk)
        return archive_product(fresh, version=fresh.version, reason=reason, by=by)


def _bring_back(product: Product, by: StaffMember | None, reason: str = "Imerudi sokoni") -> Product:
    with shop_context(product.shop_id):
        fresh = Product.objects.get(pk=product.pk)
        return bring_back_product(fresh, version=fresh.version, reason=reason, by=by)


def _code(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a refusal holds, filed under a field or not.
    error = refused.value
    if hasattr(error, "error_dict"):
        return {e.code for errors in error.error_dict.values() for e in errors if e.code}
    return {e.code for e in error.error_list if e.code}


def test_order_writer_on_foods_adds_a_foods_product(shop_a: Shop, foods_a: Side, writer: StaffMember) -> None:
    # PPL-3's template: products and prices for the Order writer, on the side they write orders for.
    pumba = _add(shop_a, writer, foods_a, name="Pumba")

    row = _row(pumba, foods_a)
    assert (pumba.name, pumba.status, pumba.created_by_id) == ("Pumba", ProductStatus.ACTIVE, writer.pk)
    assert (row.sold_here, row.created_by_id) == (True, writer.pk)


def test_adding_needs_the_code_on_every_starting_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember
) -> None:
    # A Dawa product, or one on both sides, would put a product on Dawa's counter with no say from anyone on Dawa.
    with pytest.raises(PermissionDenied):
        _add(shop_a, writer, side_a)
    with pytest.raises(PermissionDenied):
        _add(shop_a, writer, foods_a, side_a)

    with shop_context(shop_a):
        assert not Product.objects.exists()


def test_product_needs_a_side(shop_a: Shop, manager: StaffMember) -> None:
    # A product on no side would be sold nowhere, and the rule above would ask nobody (every side of none): refused.
    with pytest.raises(ValidationError) as refused:
        _add(shop_a, manager)

    assert _code(refused) == {"product.side_required"}


def test_two_adds_of_one_name_at_once_answer_name_taken(
    shop_a: Shop, foods_a: Side, manager: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Two people add the lick at the same second: each add asks whether the name is free (full_clean) before either has
    # saved, so both pass, and the second meets the table's own rule (CAT-1's review). Shown here by letting the second
    # skip the check, as it asked before the first saved. It is said as the check says it, beside the name's box, never
    # as a server error, and nothing of the second is kept: not its row, nor its side's.
    _add(shop_a, manager, foods_a)
    monkeypatch.setattr(Product, "validate_constraints", lambda self, exclude=None: None)

    with pytest.raises(ValidationError) as refused:
        _add(shop_a, manager, foods_a, name=LICK.upper())

    assert [error.code for error in refused.value.error_dict["name"]] == ["product.name_taken"]
    with shop_context(shop_a):
        assert Product.objects.count() == 1
        assert ProductSide.objects.count() == 1


def test_two_renames_of_one_name_at_once_answer_name_taken(
    shop_a: Shop, foods_a: Side, manager: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CAT-9: a rename meets the same race as an add (CAT-4's note). Two people rename two products to one name at the
    # same second; each asks whether the name is free before the other has saved. Shown, as above, by letting the
    # rename skip the check. Said beside the name, never as a server error, and the product is left as it was.
    _add(shop_a, manager, foods_a)
    pumba = _add(shop_a, manager, foods_a, name="Pumba")
    monkeypatch.setattr(Product, "validate_constraints", lambda self, exclude=None: None)

    with pytest.raises(ValidationError) as refused:
        _rename(pumba, LICK.upper(), manager)

    assert [error.code for error in refused.value.error_dict["name"]] == ["product.name_taken"]
    with shop_context(shop_a):
        kept = Product.objects.get(pk=pumba.pk)
    assert (kept.name, kept.version) == ("Pumba", 1)


def test_two_bring_backs_of_one_name_at_once_answer_name_taken(
    shop_a: Shop, foods_a: Side, manager: StaffMember, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CAT-9: a bring-back frees nothing and takes the name back, so it meets the same race: an old Pumba brought back
    # while a new Pumba is added at the same second. Said beside the name; the old one stays archived, with no audit
    # line for a bring-back that never happened.
    old = _add(shop_a, manager, foods_a, name="Pumba")
    _archive(old, manager)
    _add(shop_a, manager, foods_a, name="Pumba")
    monkeypatch.setattr(Product, "validate_constraints", lambda self, exclude=None: None)

    with pytest.raises(ValidationError) as refused:
        _bring_back(old, manager)

    assert [error.code for error in refused.value.error_dict["name"]] == ["product.name_taken"]
    with shop_context(shop_a):
        assert Product.objects.get(pk=old.pk).status == ProductStatus.ARCHIVED
        assert not AuditEvent.objects.filter(action=AuditAction.PRODUCT_BRING_BACK).exists()


def test_system_adds_with_no_key(shop_a: Shop, side_a: Side, foods_a: Side) -> None:
    # by=None: the system or the superuser, as the demo seed sets a shop up (DATA-1). Nobody's key is asked.
    lick = _add(shop_a, None, side_a, foods_a)

    assert lick.created_by_id is None
    with shop_context(shop_a):
        assert ProductSide.objects.filter(product=lick).count() == 2


def test_product_on_both_sides_changed_only_with_the_code_on_both(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Jack's B: a rename of the lick reaches Dawa's counter too, so the writer on Vyakula alone may not; the manager,
    # on every side, may. A product on Vyakula alone is the writer's to change.
    lick = _add(shop_a, manager, side_a, foods_a)
    pumba = _add(shop_a, writer, foods_a, name="Pumba")

    with pytest.raises(PermissionDenied):
        _rename(lick, "Chumvi ya mifugo", writer)
    renamed = _rename(lick, "Chumvi ya mifugo", manager)
    assert (renamed.name, renamed.version, renamed.updated_by_id) == ("Chumvi ya mifugo", 2, manager.pk)

    assert _rename(pumba, "Pumba laini", writer).name == "Pumba laini"


def test_a_side_the_product_left_asks_nothing(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # "Every side it is sold on": once Dawa takes the lick off its counter, the lick is Vyakula's alone, and the writer
    # may change it.
    lick = _add(shop_a, manager, side_a, foods_a)
    _set_row(_row(lick, side_a), manager, sold_here=False)

    assert _rename(lick, "Chumvi ya mifugo", writer).name == "Chumvi ya mifugo"


def test_a_product_sold_on_no_side_refuses_every_change(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The services keep a product sold on one side at least, but a row switched off by hand, or by an import one day,
    # would leave "every side it is sold on" empty, which asks nobody's key: an open door. It fails closed instead,
    # whoever asks, the manager on every side too. The way back is a side's own row switched on (change_product_side),
    # which asks the key on that side alone.
    lick = _add(shop_a, manager, side_a)
    with shop_context(shop_a):
        ProductSide.objects.filter(product=lick).update(sold_here=False)

    with pytest.raises(PermissionDenied):
        _rename(lick, "Chumvi ya mifugo", manager)
    with pytest.raises(PermissionDenied):
        _archive(lick, manager)

    _set_row(_row(lick, side_a), manager, sold_here=True)
    assert _rename(lick, "Chumvi ya mifugo", manager).name == "Chumvi ya mifugo"


def test_archive_and_bring_back_need_every_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Archiving hides the lick from Dawa's counter too, so it asks what a rename asks.
    lick = _add(shop_a, manager, side_a, foods_a)

    with pytest.raises(PermissionDenied):
        _archive(lick, writer)
    _archive(lick, manager)
    with pytest.raises(PermissionDenied):
        _bring_back(lick, writer)

    assert _bring_back(lick, manager).status == ProductStatus.ACTIVE


def test_a_writer_archives_and_brings_back_their_own_sides_product(
    shop_a: Shop, foods_a: Side, writer: StaffMember
) -> None:
    # The other half of the rule above: the key is asked on each side the product is sold on, never on the whole shop.
    # Pumba sits on Vyakula alone, so the writer, with the key on Vyakula alone, archives it and brings it back; a
    # whole-shop check would refuse them both times, and this test would turn red.
    pumba = _add(shop_a, writer, foods_a, name="Pumba")

    assert _archive(pumba, writer).status == ProductStatus.ARCHIVED
    assert _bring_back(pumba, writer).status == ProductStatus.ACTIVE


def test_archive_needs_a_reason_and_keeps_who_and_when(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Rule 7: archived, never deleted, with who, when and why, in the audit trail (02 §13); and the laptops drop it at
    # their next pull (an `archive` line in the change log, SYNC-1).
    lick = _add(shop_a, manager, side_a)

    with pytest.raises(ValidationError) as refused:
        _archive(lick, manager, reason="   ")
    assert _code(refused) == {"product.reason_required"}

    archived = _archive(lick, manager)
    assert (archived.status, archived.version) == (ProductStatus.ARCHIVED, 2)
    with shop_context(shop_a):
        line = AuditEvent.objects.get(subject_id=lick.pk)
        last = Change.objects.filter(record_id=lick.pk).latest("seq")
    assert (line.action, line.reason, line.created_by_id) == (AuditAction.PRODUCT_ARCHIVE, "Haiuzwi tena", manager.pk)
    assert (line.before, line.after) == ({"status": "active"}, {"status": "archived"})
    assert (last.entity, last.op) == ("product", ChangeOp.ARCHIVE)


def test_bring_back_keeps_who_and_why(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    lick = _add(shop_a, manager, side_a)
    _archive(lick, manager)

    _bring_back(lick, manager)

    with shop_context(shop_a):
        line = AuditEvent.objects.get(subject_id=lick.pk, action=AuditAction.PRODUCT_BRING_BACK)
        last = Change.objects.filter(record_id=lick.pk).latest("seq")
    assert (line.reason, line.before, line.after) == ("Imerudi sokoni", {"status": "archived"}, {"status": "active"})
    assert last.op == ChangeOp.UPSERT


def test_archive_and_bring_back_only_once(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # An archived product isn't archived again, nor an active one brought back: each would write a line for nothing.
    lick = _add(shop_a, manager, side_a)
    with pytest.raises(ValidationError) as refused:
        _bring_back(lick, manager)
    assert _code(refused) == {"product.not_archived"}

    _archive(lick, manager)
    with pytest.raises(ValidationError) as refused:
        _archive(lick, manager)
    assert _code(refused) == {"product.archived"}


def test_archived_product_cannot_be_changed(shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember) -> None:
    # An archived product is out of the lists: a change to it would reach no screen, and come back as a surprise when it
    # is brought back. Bring it back first.
    lick = _add(shop_a, manager, side_a)
    row = _row(lick, side_a)
    _archive(lick, manager)

    with pytest.raises(ValidationError) as refused:
        _rename(lick, "Chumvi ya mifugo", manager)
    assert _code(refused) == {"product.archived"}
    with pytest.raises(ValidationError) as refused:
        _set_row(row, manager, shelf_label="Rafu 3")
    assert _code(refused) == {"product.archived"}
    with shop_context(shop_a), pytest.raises(ValidationError) as refused:
        put_on_side(Product.objects.get(pk=lick.pk), foods_a, row_id=uuid.uuid7(), by=manager)
    assert _code(refused) == {"product.archived"}


def test_who_may_is_asked_before_anything_else(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Someone without the key learns nothing about a product they may not touch: not that it is archived, nor that a
    # reason is missing, nor that it is still active. Each refusal is the same 403 (permission_denied).
    dewormer = _add(shop_a, manager, side_a, name="Dawa ya minyoo")
    row = _row(dewormer, side_a)

    with pytest.raises(PermissionDenied):
        _bring_back(dewormer, writer)
    with pytest.raises(PermissionDenied):
        _archive(dewormer, writer, reason="   ")
    _archive(dewormer, manager)
    with pytest.raises(PermissionDenied):
        _rename(dewormer, "Dawa ya minyoo ya ng'ombe", writer)
    with pytest.raises(PermissionDenied):
        _set_row(row, writer, shelf_label="Rafu 3")
    with shop_context(shop_a), pytest.raises(PermissionDenied):
        put_on_side(Product.objects.get(pk=dewormer.pk), side_a, row_id=uuid.uuid7(), by=writer)


def test_bring_back_refused_while_the_name_is_taken(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Archiving freed the name, and a new Pumba took it: two active Pumbas would be one product to a seller searching.
    old = _add(shop_a, manager, side_a, name="Pumba")
    _archive(old, manager)
    _add(shop_a, manager, side_a, name="Pumba")

    with pytest.raises(ValidationError) as refused:
        _bring_back(old, manager)

    assert _code(refused) == {"product.name_taken"}


def test_on_the_demo_the_seeds_products_stay_as_made(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # Jack, CAT-9: A. On the demo every visitor logs in as Meneja (OPS-3), who holds product.manage on every side. A
    # visitor who renamed the seed's Pumba "xxx", or stopped selling it, would spoil it for every other visitor until
    # the morning's seed. The seed's products are those the system made, with no one named as their adder (by=None),
    # as the seed's people are (demo.people_fixed). Each refusal leaves the product as it was.
    settings.DEMO_SEED = True
    pumba = _add(shop_a, None, side_a, name="Pumba")
    stopped = _add(shop_a, None, side_a, name="Pumba ya ngano")
    _archive(stopped, None)

    acts: list[Callable[[], Product]] = [
        lambda: _rename(pumba, "xxx", manager),
        lambda: _archive(pumba, manager),
        lambda: _bring_back(stopped, manager),
    ]
    for act in acts:
        with pytest.raises(ValidationError) as refused:
            act()
        assert _code(refused) == {"demo.products_fixed"}

    with shop_context(shop_a):
        assert Product.objects.get(pk=pumba.pk).version == 1
        assert Product.objects.get(pk=stopped.pk).status == ProductStatus.ARCHIVED


def test_a_visitors_own_product_changes_on_the_demo(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # A product a visitor added names Meneja as its adder: trying Badilisha, Acha kuuza and Rudisha on it is the point.
    settings.DEMO_SEED = True
    own = _add(shop_a, manager, side_a, name="Pumba ya mtama")

    assert _rename(own, "Pumba ya mtama nyekundu", manager).name == "Pumba ya mtama nyekundu"
    assert _archive(own, manager).status == ProductStatus.ARCHIVED
    assert _bring_back(own, manager).status == ProductStatus.ACTIVE


def test_the_system_still_changes_the_seeds_products_on_the_demo(
    shop_a: Shop, side_a: Side, settings: Settings
) -> None:
    # The rule stops people, not the system, as for the seed's people: the seed itself passes no `by`.
    settings.DEMO_SEED = True
    pumba = _add(shop_a, None, side_a, name="Pumba")

    assert _archive(pumba, None).status == ProductStatus.ARCHIVED


def test_the_seeds_products_change_off_the_demo(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Off the demo nothing is a seed: a real shop's product made by the system, by an import one day (DATA-4), is the
    # manager's to change.
    pumba = _add(shop_a, None, side_a, name="Pumba")

    assert _rename(pumba, "Pumba laini", manager).name == "Pumba laini"


def test_on_the_demo_the_seeds_sides_stay_as_made(
    shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # CAT-11 (demo.products_fixed): putting the seed's Pumba on Vyakula, or moving its Dawa shelf, would spoil it for
    # the next visitor too. Each refusal leaves its sides as they were.
    settings.DEMO_SEED = True
    pumba = _add(shop_a, None, side_a, name="Pumba")
    dawa = _row(pumba, side_a)

    acts: list[Callable[[], ProductSide]] = [
        lambda: _put_on(pumba, foods_a, manager),
        lambda: _set_row(dawa, manager, shelf_label="Rafu 9"),
    ]
    for act in acts:
        with pytest.raises(ValidationError) as refused:
            act()
        assert _code(refused) == {"demo.products_fixed"}

    with shop_context(shop_a):
        assert list(ProductSide.objects.filter(product=pumba).values_list("side_id", "version")) == [(side_a.pk, 1)]


def test_a_visitors_own_products_sides_change_on_the_demo(
    shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # A visitor's own product: putting it on Vyakula and moving its shelf is theirs to try.
    settings.DEMO_SEED = True
    own = _add(shop_a, manager, side_a, name="Pumba ya mtama")

    assert _put_on(own, foods_a, manager).side_id == foods_a.pk
    assert _set_row(_row(own, side_a), manager, shelf_label="Rafu 2").shelf_label == "Rafu 2"


def test_product_side_changed_with_the_code_on_that_side(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # A side's own row is that side's business: the writer sets Vyakula's reorder level for the lick, never Dawa's
    # shelf.
    lick = _add(shop_a, manager, side_a, foods_a)

    row = _set_row(_row(lick, foods_a), writer, reorder_level=Decimal("50"), reorder_qty=Decimal("200"))
    assert (row.reorder_level, row.reorder_qty) == (Decimal("50"), Decimal("200"))
    assert (row.version, row.updated_by_id) == (2, writer.pk)

    with pytest.raises(PermissionDenied):
        _set_row(_row(lick, side_a), writer, shelf_label="Rafu 2")


def test_putting_on_a_new_side_needs_the_code_there(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # Putting a product on Vyakula changes what Vyakula sells, and nothing on Dawa: the writer may put Dawa's dewormer
    # on Vyakula too, and may not put Vyakula's pumba on Dawa.
    dewormer = _add(shop_a, manager, side_a, name="Dawa ya minyoo")
    pumba = _add(shop_a, writer, foods_a, name="Pumba")

    row_id = uuid.uuid7()
    with shop_context(shop_a):
        row = put_on_side(dewormer, foods_a, row_id=row_id, by=writer, shelf_label=" Rafu 5 ")
        # The form's own id is the row's (ADR-0007), so the same form sent twice is answered with this row (CAT-4).
        assert (row.pk, row.side_id, row.sold_here, row.shelf_label) == (row_id, foods_a.pk, True, "Rafu 5")
        with pytest.raises(PermissionDenied):
            put_on_side(pumba, side_a, row_id=uuid.uuid7(), by=writer)


def test_put_on_a_side_once(shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember) -> None:
    # The row is there already, switched on or off: it is switched on again (change_product_side), never made twice,
    # which would give the side two shelf labels for one product.
    lick = _add(shop_a, manager, side_a, foods_a)
    _set_row(_row(lick, foods_a), manager, sold_here=False)

    for side in (side_a, foods_a):
        with shop_context(shop_a), pytest.raises(ValidationError) as refused:
            put_on_side(Product.objects.get(pk=lick.pk), side, row_id=uuid.uuid7(), by=manager)
        assert _code(refused) == {"product_side.taken"}


def test_last_side_cannot_be_taken_off(shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember) -> None:
    # A product is sold on one side at least: off its last one it is sold nowhere, and the rule above would ask nobody.
    # Archive it instead. Off one of two, and back on, is fine.
    lick = _add(shop_a, manager, side_a, foods_a)
    off = _set_row(_row(lick, side_a), manager, sold_here=False)
    assert off.sold_here is False

    with pytest.raises(ValidationError) as refused:
        _set_row(_row(lick, foods_a), manager, sold_here=False)
    assert _code(refused) == {"product.last_side"}

    assert _set_row(off, manager, sold_here=True).sold_here is True


def test_a_stale_copy_is_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Two people change the lick at once: the second read it before the first saved, so theirs is refused (409), never
    # written over the first's (02 §1).
    lick = _add(shop_a, manager, side_a)
    _rename(lick, "Chumvi ya mifugo", manager)

    with shop_context(shop_a), pytest.raises(VersionConflict):
        archive_product(lick, version=1, reason="Haiuzwi tena", by=manager)


def test_a_persons_keys_are_read_once_per_action(
    monkeypatch: pytest.MonkeyPatch, shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember
) -> None:
    # Each read of a person's keys is two queries (held_permissions). An action that asks on two sides reads them once,
    # not once per side: a shop with five sides costs what one with two does.
    reads: list[object] = []
    read = people_permissions._read_permissions

    def counted(*args: Any, **kwargs: Any) -> HeldPermissions:
        reads.append(args[0])
        return read(*args, **kwargs)

    monkeypatch.setattr(people_permissions, "_read_permissions", counted)

    lick = _add(shop_a, manager, side_a, foods_a)
    assert len(reads) == 1
    _rename(lick, "Chumvi ya mifugo", manager)
    assert len(reads) == 2


def test_links_stay_in_one_shop(
    shop_a: Shop, side_a: Side, side_b: Side, staff_b: StaffMember, manager: StaffMember
) -> None:
    # T1: shop B's side, or a person of shop B, in shop A's product is a bug in the calling code, never a person's
    # mistake: a server error, before anything is written.
    with pytest.raises(ShopMismatch):
        _add(shop_a, manager, side_b)
    with pytest.raises(ShopMismatch):
        _add(shop_a, staff_b, side_a)
    lick = _add(shop_a, manager, side_a)
    with shop_context(shop_a), pytest.raises(ShopMismatch):
        put_on_side(lick, side_b, row_id=uuid.uuid7(), by=manager)

    with shop_context(shop_a):
        assert Product.objects.count() == 1


def test_every_save_is_recorded_for_the_laptops(
    shop_a: Shop, side_a: Side, foods_a: Side, manager: StaffMember
) -> None:
    # Each saved row gets a line in the shop's change log, so the laptops' copy (CAT-6) gets every change from the
    # first.
    lick = _add(shop_a, manager, side_a)
    _rename(lick, "Chumvi ya mifugo", manager)
    with shop_context(shop_a):
        row = put_on_side(Product.objects.get(pk=lick.pk), foods_a, row_id=uuid.uuid7(), by=manager)
    _set_row(row, manager, shelf_label="Rafu 2")

    # Only the catalog's lines: the fixtures' sides and people wrote lines of their own first.
    with shop_context(shop_a):
        catalog = Change.objects.filter(entity__in=["product", "product_side"]).order_by("seq")
        lines = list(catalog.values_list("entity", "op"))
    assert lines == [
        ("product", ChangeOp.UPSERT),
        ("product_side", ChangeOp.UPSERT),
        ("product", ChangeOp.UPSERT),
        ("product_side", ChangeOp.UPSERT),
        ("product_side", ChangeOp.UPSERT),
    ]
