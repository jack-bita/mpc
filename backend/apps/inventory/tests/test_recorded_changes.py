"""apps/inventory/tests/test_recorded_changes.py — every stock change written in the shop's change log, so the laptops
learn of it at their next pull (STK-2, SYNC-1).

A laptop knows a total changed only from the change log (apps/core/changes.py): a posting that moved pumba's total with
no line there would leave every laptop showing the old number until its next full refill. So post_movements and
reverse_movement name each total they change, and find_or_add_batch names the batch it adds. A sale's own block (SALE-2)
opens recording_changes itself and the stock services join it, so the numbers come once, at its end (03 §5.5).

The shop: shop A with its Dawa side (side_a) and its one stock place. Pumba is counted in kg with no lots; a tick dip,
in litres, tracks batches. Fake data only (rule 10).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product
from apps.core.changes import recording_changes
from apps.core.models import Change
from apps.core.tenancy import shop_context
from apps.inventory.models import Batch, MovementType, StockBalance, StockMovement
from apps.inventory.services import StockLine, find_or_add_batch, post_movements, reverse_movement
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side, StockLocation
from tests.change_log import lines_written

pytestmark = pytest.mark.django_db

DOCUMENT = "test_document"  # a test-only source, as in test_posting.py


def _product(shop: Shop, side: Side, name: str, *, unit: str = "kg", tracks_batches: bool = False) -> Product:
    with shop_context(shop):
        return add_product(
            shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit=unit,
            sides=[StartingSide(side)],
            by=None,
            tracks_batches=tracks_batches,
        )


@pytest.fixture
def pumba(shop_a: Shop, side_a: Side) -> Product:
    return _product(shop_a, side_a, "Pumba ya mahindi")


@pytest.fixture
def dip(shop_a: Shop, side_a: Side) -> Product:
    return _product(shop_a, side_a, "Dawa ya kuogesha 1 L", unit="L", tracks_batches=True)


@pytest.fixture
def shelf(shop_a: Shop, side_a: Side) -> StockLocation:
    with shop_context(shop_a):
        return StockLocation.objects.get(side=side_a, is_default=True)


def _batch(product: Product, lot: str) -> Batch:
    with shop_context(product.shop):
        return find_or_add_batch(
            product, lot_number=lot, expiry_date=dt.date(2027, 6, 30), received_at=timezone.now(), by=None
        )


def _post(type: MovementType, *lines: StockLine) -> list[StockMovement]:
    return post_movements(
        type=type,
        lines=lines,
        source_type=DOCUMENT,
        source_id=uuid.uuid7(),
        occurred_at=timezone.now(),
        by=None,
    )


def _total_id(place: StockLocation, product: Product, batch: Batch | None = None) -> uuid.UUID:
    return StockBalance.objects.get(location=place, product=product, batch=batch).pk


def test_a_posting_records_each_total_it_changes(
    shop_a: Shop, pumba: Product, dip: Product, shelf: StockLocation
) -> None:
    # A delivery of pumba and two lots of the dip moves three totals: each gets its line, and the book's lines none, as
    # the book never leaves the server (S1).
    one, two = _batch(dip, "LT-1"), _batch(dip, "LT-2")
    with shop_context(shop_a), lines_written(shop_a) as lines:
        _post(
            MovementType.RECEIPT,
            StockLine(shelf, pumba, Decimal("500")),
            StockLine(shelf, dip, Decimal("12"), batch=one),
            StockLine(shelf, dip, Decimal("6"), batch=two),
        )
    with shop_context(shop_a):
        totals = {_total_id(shelf, pumba), _total_id(shelf, dip, one), _total_id(shelf, dip, two)}
    assert sorted(lines) == sorted(("stock_balance", total, "upsert") for total in totals)


def test_a_documents_totals_are_numbered_in_a_fixed_order(
    shop_a: Shop, pumba: Product, dip: Product, shelf: StockLocation
) -> None:
    # One delivery moves two totals: they get their numbers by the totals' ids, whatever order the database reads the
    # rows in, so the log reads the same each time the same document is posted. The dip's total is the older, made by
    # an earlier delivery; this one names pumba first, and PostgreSQL's update writes pumba's row first, so a read in
    # the rows' own order would give pumba first too.
    lot = _batch(dip, "LT-1")
    with shop_context(shop_a):
        _post(MovementType.RECEIPT, StockLine(shelf, dip, Decimal("6"), batch=lot))
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("1")))
    with shop_context(shop_a), lines_written(shop_a) as lines:
        _post(
            MovementType.RECEIPT,
            StockLine(shelf, pumba, Decimal("500")),
            StockLine(shelf, dip, Decimal("12"), batch=lot),
        )
    with shop_context(shop_a):
        older, newer = _total_id(shelf, dip, lot), _total_id(shelf, pumba)
    assert older < newer
    assert [record for _code, record, _op in lines] == [older, newer]


def test_two_lines_of_one_total_record_it_once(shop_a: Shop, pumba: Product, shelf: StockLocation) -> None:
    # One sale may rightly post two lines of pumba (a bag and some kilos loose): one total, so one line in the log.
    with shop_context(shop_a), lines_written(shop_a) as lines:
        _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-50")), StockLine(shelf, pumba, Decimal("-12.5")))
    with shop_context(shop_a):
        assert lines == [("stock_balance", _total_id(shelf, pumba), "upsert")]


def test_a_refused_posting_records_nothing(shop_a: Shop, pumba: Product, shelf: StockLocation) -> None:
    # A line of 0 is refused: nothing is written, not in the book and not in the log.
    with shop_context(shop_a), lines_written(shop_a) as lines, pytest.raises(ValidationError):
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")), StockLine(shelf, pumba, Decimal("0")))
    assert lines == []


def test_a_reversal_records_its_total(shop_a: Shop, pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # 3 bags booked sold by mistake are put back: the total moves again, so the laptops hear of it again.
    with shop_context(shop_a):
        [wrong] = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
    with shop_context(shop_a), lines_written(shop_a) as lines:
        reverse_movement(wrong, reason="mteja hakuchukua", by=staff_a)
    with shop_context(shop_a):
        assert lines == [("stock_balance", _total_id(shelf, pumba), "upsert")]


def test_a_refused_reversal_records_nothing(
    shop_a: Shop, pumba: Product, shelf: StockLocation, staff_a: StaffMember
) -> None:
    # A line fixed already can't be fixed again (stock.reversed_already): refused after the product's lock, inside the
    # block, so nothing is written, and the log gets no line for a total that didn't move.
    with shop_context(shop_a):
        [wrong] = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
        reverse_movement(wrong, reason="mteja hakuchukua", by=staff_a)
    with shop_context(shop_a), lines_written(shop_a) as lines, pytest.raises(ValidationError):
        reverse_movement(wrong, reason="tena", by=staff_a)
    assert lines == []


def test_a_new_batch_is_recorded_once(shop_a: Shop, dip: Product) -> None:
    # The first delivery of lot LT-1 adds it, and the laptops hear of it; the second finds it, and writes nothing.
    with lines_written(shop_a) as first:
        added = _batch(dip, "LT-1")
    assert first == [("batch", added.pk, "upsert")]
    with lines_written(shop_a) as again:
        assert _batch(dip, " lt-1 ") == added
    assert again == []


def test_a_deliverys_block_numbers_its_new_lot_and_total_once(shop_a: Shop, dip: Product, shelf: StockLocation) -> None:
    # A delivery (STK-3) adds a new lot, then posts its litres, inside its own block: both services join it, so the lot
    # and its total are numbered together at the block's end, the lot first, as it was named first.
    with shop_context(shop_a):
        with recording_changes(shop_a):
            lot = find_or_add_batch(
                dip, lot_number="LT-9", expiry_date=dt.date(2027, 6, 30), received_at=timezone.now(), by=None
            )
            _post(MovementType.RECEIPT, StockLine(shelf, dip, Decimal("12"), batch=lot))
            # Joined, not numbered yet.
            assert not Change.objects.filter(entity__in=["batch", "stock_balance"]).exists()
        lines = list(
            Change.objects.filter(entity__in=["batch", "stock_balance"])
            .order_by("seq")
            .values_list("entity", "record_id")
        )
        assert lines == [("batch", lot.pk), ("stock_balance", _total_id(shelf, dip, lot))]


def test_a_sales_block_numbers_its_stock_once(shop_a: Shop, pumba: Product, shelf: StockLocation) -> None:
    # A sale opens its own block (SALE-2) and posts its stock inside it: the stock services join that block, so their
    # lines are numbered at its end, with the sale's, not one by one as each service ends (03 §5.5, SYNC-1).
    with shop_context(shop_a):
        with recording_changes(shop_a):
            _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-50")))
            _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-12.5")))
            # Joined, not numbered yet: no line in the log while the sale's block is open.
            assert not Change.objects.filter(entity="stock_balance").exists()
        # The two postings changed one total, which the block names once.
        assert list(Change.objects.filter(entity="stock_balance").values_list("record_id", flat=True)) == [
            _total_id(shelf, pumba)
        ]
