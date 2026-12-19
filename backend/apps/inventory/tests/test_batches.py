"""apps/inventory/tests/test_batches.py — a batch: one lot of a drug, with its expiry (02 §7, STK-1).

Two boxes of the same tick dip can come from different lots, with different expiry dates. A batch is one such lot, and
every stock line of a product that tracks batches names one (S3), so the shop knows which box sold and which expires
first. The same product, lot and expiry is one batch, never two: two rows would split one lot's stock in two, and the
expiry list (STK-11) would show the lot twice. An unknown expiry counts as one value too, not as "different every
time", as PostgreSQL's NULL would by default.

The shop: shop A with its Dawa side (side_a), and a made-up tick dip that tracks batches. Each test works inside
`shop_context(shop_a)`, as a visit does (CORE-2).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product, change_product, write_units
from apps.core.changes import recording_changes
from apps.core.links import link_type_of
from apps.core.tenancy import ShopMismatch, shop_context
from apps.inventory import services
from apps.inventory.models import Batch
from apps.inventory.services import find_or_add_batch
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side
from tests.change_log import lines_written
from tests.concurrency import in_another_transaction, wait_until_someone_waits_for_me

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): a made-up drug, lots and dates.
DIP = "Dawa ya kuogesha 1 L"
LOT = "LT-2026-07"
EXPIRY = dt.date(2027, 6, 30)


def _product(shop: Shop, side: Side, *, name: str = DIP, tracks_batches: bool = True) -> Product:
    # A product of `shop` in litres on `side`, added by the system.
    with shop_context(shop):
        return add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="L",
            sides=[StartingSide(side)],
            by=None,
            tracks_batches=tracks_batches,
        )


@pytest.fixture
def dip(shop_a: Shop, side_a: Side) -> Product:
    return _product(shop_a, side_a)


def _find(product: Product, **given: object) -> Batch:
    # find_or_add_batch with the lot and expiry above unless the test gives others, received now, by the system.
    values: dict[str, object] = {
        "lot_number": LOT,
        "expiry_date": EXPIRY,
        "received_at": timezone.now(),
        "by": None,
    }
    values.update(given)
    with shop_context(product.shop):
        return find_or_add_batch(product, **values)  # type: ignore[arg-type]


def test_batch_unique_per_product_lot_expiry(dip: Product) -> None:
    # The same lot and expiry, asked twice, is the one row: the second delivery of lot LT-2026-07 adds to its stock.
    first = _find(dip)
    again = _find(dip)
    assert again.pk == first.pk
    with shop_context(dip.shop):
        assert Batch.objects.filter(product=dip).count() == 1


def test_batch_lot_matched_whatever_the_letter_case(dip: Product) -> None:
    # A lot printed "LT-2026-07" and typed "lt-2026-07 " is the same lot: case and spaces around it don't count. The
    # row keeps the lot as first typed.
    first = _find(dip)
    again = _find(dip, lot_number=" lt-2026-07 ")
    assert again.pk == first.pk
    assert again.lot_number == LOT


def test_batch_unknown_expiry_is_one_batch(dip: Product) -> None:
    # A lot whose expiry nobody could read is one batch, however many deliveries bring it (nulls not distinct).
    first = _find(dip, expiry_date=None)
    again = _find(dip, expiry_date=None)
    assert again.pk == first.pk


def test_batch_another_expiry_is_another_batch(dip: Product, shop_a: Shop, side_a: Side) -> None:
    # The same lot number with another expiry, or on another product, is another batch.
    first = _find(dip)
    later = _find(dip, expiry_date=EXPIRY + dt.timedelta(days=1))
    unknown = _find(dip, expiry_date=None)
    other = _find(_product(shop_a, side_a, name="Dawa ya minyoo"))
    assert len({first.pk, later.pk, unknown.pk, other.pk}) == 4


def test_batch_found_keeps_its_first_facts(dip: Product) -> None:
    # A lot found again comes back as it was first written: its cost and supplier are the first delivery's (D11's
    # "the batch's own cost"); a later delivery's own cost goes on its own lines (STK-3).
    first = _find(dip, unit_cost=Decimal("2500"), supplier="Msambazaji wa Mfano")
    again = _find(dip, unit_cost=Decimal("2700"), supplier="Mwingine")
    assert again.pk == first.pk
    assert again.unit_cost == Decimal("2500")
    assert again.supplier == "Msambazaji wa Mfano"


def test_batch_unique_in_the_database(dip: Product) -> None:
    # The last guard (03 §5.6): a second row for the same lot, written past the service, is refused by PostgreSQL,
    # an unknown expiry and another letter case included.
    with shop_context(dip.shop):
        Batch.objects.create(
            shop=dip.shop, product=dip, lot_number=LOT, expiry_date=None, first_received_at=timezone.now()
        )
        with pytest.raises(IntegrityError, match="inventory_batch_lot_unique"), transaction.atomic():
            Batch.objects.create(
                shop=dip.shop, product=dip, lot_number="lt-2026-07", expiry_date=None, first_received_at=timezone.now()
            )


def test_batch_refused_for_product_without_batches(shop_a: Shop, side_a: Side) -> None:
    # Pumba is counted in kg with no lots: a batch for it is a bug in the calling code's choice of product, said with a
    # code (S3), and no row is written.
    pumba = _product(shop_a, side_a, name="Pumba ya mahindi", tracks_batches=False)
    with pytest.raises(ValidationError) as refused:
        _find(pumba)
    assert refused.value.error_dict["product"][0].code == "batch.product_without_batches"
    with shop_context(shop_a):
        assert not Batch.objects.exists()


def test_batch_read_against_the_product_as_it_is_now(dip: Product) -> None:
    # The caller read the dip a moment ago, tracking batches; Meneja has switched batches off since, before any stock
    # moved (change_product). The batch is checked against the product read again under its lock, so no stray batch is
    # added for a product that has none; and a posting, which takes the same lock, comes after it, never in between.
    stale = dip
    with shop_context(dip.shop):
        fresh = Product.objects.get(pk=dip.pk)
        change_product(
            fresh,
            version=fresh.version,
            name=fresh.name,
            other_names=fresh.other_names,
            base_unit=fresh.base_unit_id,
            barcodes=fresh.barcodes,
            tracks_batches=False,
            prescription_only=fresh.prescription_only,
            tags=[],
            by=None,
        )
    assert stale.tracks_batches
    with pytest.raises(ValidationError) as refused:
        _find(stale)
    assert refused.value.error_dict["product"][0].code == "batch.product_without_batches"
    with shop_context(dip.shop):
        assert not Batch.objects.exists()


def test_batch_lot_required(dip: Product) -> None:
    # A batch with no lot can't be told from the next: refused beside the lot's box.
    with pytest.raises(ValidationError) as refused:
        _find(dip, lot_number="  ")
    assert refused.value.error_dict["lot_number"][0].code == "batch.lot_blank"


@pytest.mark.parametrize("cost", [Decimal("0"), Decimal("-1"), Decimal("2500.50")])
def test_batch_cost_whole_above_zero(dip: Product, cost: Decimal) -> None:
    # A batch's buying price per base unit is whole shillings above 0, as a product's is (CAT-2); none is "unknown".
    with pytest.raises(ValidationError) as refused:
        _find(dip, unit_cost=cost)
    assert refused.value.error_dict["unit_cost"][0].code == "batch.cost_invalid"


def test_batch_of_another_shops_product_refused(shop_b: Shop, side_b: Side, shop_a: Shop) -> None:
    # T1: shop B's drug, asked for inside shop A's visit, is a bug in the calling code: a server error.
    theirs = _product(shop_b, side_b)
    with shop_context(shop_a), pytest.raises(ShopMismatch):
        find_or_add_batch(theirs, lot_number=LOT, expiry_date=EXPIRY, received_at=timezone.now(), by=None)


def test_batch_by_a_person_of_another_shop_refused(dip: Product, staff_b: StaffMember) -> None:
    with pytest.raises(ShopMismatch):
        _find(dip, by=staff_b)


def test_batch_remembers_who_added_it(dip: Product, staff_a: StaffMember) -> None:
    batch = _find(dip, by=staff_a)
    assert batch.created_by_id == staff_a.pk


def test_batch_never_deleted(dip: Product) -> None:
    # Rule 7: a stock line names its batch, so a batch is never deleted, in PostgreSQL itself.
    batch = _find(dip)
    with shop_context(dip.shop), pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
        Batch.objects.filter(pk=batch.pk).delete()


def test_batch_product_never_changes(dip: Product, shop_a: Shop, side_a: Side) -> None:
    # A batch moved to another product would carry the first one's stock lines with it: the product is kept as first
    # written, in PostgreSQL itself.
    batch = _find(dip)
    other = _product(shop_a, side_a, name="Dawa ya minyoo")
    with (
        shop_context(shop_a),
        pytest.raises(IntegrityError, match="product_id is kept as it was first written"),
        transaction.atomic(),
    ):
        Batch.objects.filter(pk=batch.pk).update(product=other)


def test_batch_has_a_type_code(dip: Product) -> None:
    # Its edits' history names it by its code (ADR-0036), as the stock lines will link to it.
    assert link_type_of(_find(dip)) == "batch"


@pytest.mark.django_db(transaction=True)
def test_one_lot_added_twice_at_once_is_one_batch(shop_a: Shop, side_a: Side) -> None:
    # Two deliveries of the same new lot, saved at the same second on two laptops. The second waits on the product's
    # lock until the first commits, then finds the first one's row: one batch, never two, and never an error. And one
    # line in the change log, the first's: the lot found again changed nothing, so the laptops hear of it once (STK-2).
    write_units()  # a transaction test runs after tests that empty every table, units included (write_units)
    dip = _product(shop_a, side_a)

    def second() -> object:
        return _find(dip)

    with lines_written(shop_a) as lines:
        with shop_context(shop_a), recording_changes(shop_a):
            first = _find(dip)
            thread, ended = in_another_transaction(second)
            # The first holds the product's lock until it commits: the second must be waiting for it now.
            wait_until_someone_waits_for_me()
        thread.join()
    assert isinstance(ended[0], Batch), ended[0]
    assert ended[0].pk == first.pk
    with shop_context(shop_a):
        assert Batch.objects.count() == 1
    assert lines == [("batch", first.pk, "upsert")]


def test_lot_met_at_the_insert_is_given_back(dip: Product, monkeypatch: pytest.MonkeyPatch) -> None:
    # The last guard behind the lock: should the lookup miss a lot that is there (a caller that came in some other way),
    # the insert meets the unique rule, only its savepoint goes back, and the row there is given back; the caller's
    # transaction goes on.
    first = _find(dip)
    real = services._existing
    calls: list[int] = []

    def misses_once(batch: Batch) -> Batch | None:
        calls.append(1)
        return None if len(calls) == 1 else real(batch)

    monkeypatch.setattr(services, "_existing", misses_once)
    with lines_written(dip.shop) as lines, shop_context(dip.shop), recording_changes(dip.shop):
        again = _find(dip)
        # The transaction still works after the savepoint went back.
        assert Batch.objects.count() == 1
    assert again.pk == first.pk
    assert len(calls) == 2
    # The lot met at the insert was there already: nothing changed, so no line for the laptops (STK-2), though the
    # insert was tried (its savepoint went back, and record_change comes only after it).
    assert lines == []


def test_another_rule_at_the_insert_is_raised(dip: Product, monkeypatch: pytest.MonkeyPatch) -> None:
    # A refusal at the insert that no lot explains is a bug, said as it is, never hidden as "found".
    _find(dip)
    monkeypatch.setattr(services, "_existing", lambda batch: None)
    with pytest.raises(IntegrityError, match="inventory_batch_lot_unique"):
        _find(dip)
