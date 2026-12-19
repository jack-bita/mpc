"""apps/inventory/tests/test_reversal.py — fixing a wrong line of the stock book (02 §7, S4, STK-1).

A line of the book is never changed or deleted (T2). A seller who booked 3 bags of pumba sold when the customer took
none fixes it with a reversal: a new line of +150 kg that points at the wrong one, with a reason and a name (S4). The
total goes back, and the book still shows what happened, both lines. A line is reversed once at most, and a reversal is
never itself reversed: the right line is posted again instead.

The shop: shop A with its Dawa side (side_a) and its one stock place. Each test works inside `shop_context(shop_a)`,
as a visit does (CORE-2).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product
from apps.core.tenancy import ShopMismatch, shop_context
from apps.inventory.models import MovementType, StockBalance, StockMovement
from apps.inventory.services import StockLine, find_or_add_batch, post_movements, reverse_movement
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side, StockLocation

pytestmark = pytest.mark.django_db

# Fake data only (rule 10).
DOCUMENT = "test_document"  # a test-only source, as in test_posting.py
WHY = "mteja hakuchukua"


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


def _place(shop: Shop, side: Side) -> StockLocation:
    with shop_context(shop):
        return StockLocation.objects.get(side=side, is_default=True)


@pytest.fixture
def pumba(shop_a: Shop, side_a: Side) -> Product:
    return _product(shop_a, side_a, "Pumba ya mahindi")


@pytest.fixture
def shelf(shop_a: Shop, side_a: Side) -> StockLocation:
    return _place(shop_a, side_a)


def _post(type: MovementType, line: StockLine) -> StockMovement:
    with shop_context(line.product.shop):
        [saved] = post_movements(
            type=type,
            lines=[line],
            source_type=DOCUMENT,
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=None,
        )
        return saved


def _reverse(line: StockMovement, by: StaffMember | None, reason: str = WHY) -> StockMovement:
    with shop_context(line.shop_id):
        return reverse_movement(line, reason=reason, by=by)


def _total(place: StockLocation, product: Product) -> Decimal:
    with shop_context(product.shop):
        return StockBalance.objects.get(location=place, product=product, batch=None).quantity


def test_reversal_puts_the_stock_back(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # 500 kg in, 3 bags booked sold by mistake (−150), then fixed: the total is 500 again, and the book keeps all three.
    _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")))
    sale = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150"), unit_cost=Decimal("1100")))
    fix = _reverse(sale, staff_a)
    assert _total(shelf, pumba) == Decimal("500")
    with shop_context(pumba.shop):
        assert [row.quantity for row in StockMovement.objects.order_by("id")] == [
            Decimal("500"),
            Decimal("-150"),
            Decimal("150"),
        ]
    # The fix is the wrong line's mirror: same place, product, batch, buying price and document, with who and why.
    assert (fix.type, fix.reverses_id, fix.location_id, fix.product_id, fix.batch_id) == (
        MovementType.REVERSAL,
        sale.pk,
        shelf.pk,
        pumba.pk,
        None,
    )
    assert (fix.unit_cost, fix.source_type, fix.source_id) == (sale.unit_cost, sale.source_type, sale.source_id)
    assert (fix.reason, fix.created_by_id) == (WHY, staff_a.pk)


def test_reversal_of_a_drug_keeps_its_lot(
    shop_a: Shop, side_a: Side, shelf: StockLocation, staff_a: StaffMember
) -> None:
    # The lot's own total goes back, not another lot's.
    dip = _product(shop_a, side_a, "Dawa ya kuogesha 1 L", unit="L", tracks_batches=True)
    with shop_context(shop_a):
        lot = find_or_add_batch(
            dip, lot_number="LT-1", expiry_date=dt.date(2027, 6, 30), received_at=timezone.now(), by=None
        )
    wrong = _post(MovementType.RECEIPT, StockLine(shelf, dip, Decimal("20"), batch=lot))
    fix = _reverse(wrong, staff_a)
    assert fix.batch_id == lot.pk
    with shop_context(shop_a):
        assert StockBalance.objects.get(location=shelf, product=dip, batch=lot).quantity == Decimal("0")


def test_movement_reversed_once(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # Two fixes of one sale would put its stock back twice.
    sale = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
    _reverse(sale, staff_a)
    with pytest.raises(ValidationError) as refused:
        _reverse(sale, staff_a)
    assert refused.value.code == "stock.reversed_already"
    assert _total(shelf, pumba) == Decimal("0")


def test_reversal_never_reversed(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # A wrong fix is not undone by a fix of the fix: the right line is posted again, so the book reads plainly.
    sale = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
    fix = _reverse(sale, staff_a)
    with pytest.raises(ValidationError) as refused:
        _reverse(fix, staff_a)
    assert refused.value.code == "stock.reversal_reversed"


def test_reversal_needs_a_reason_and_a_name(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # S4, as a loss and an adjustment (test_posting.py): spaces alone are no reason, the system alone is no name.
    sale = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
    for by, reason in [(staff_a, ""), (staff_a, "  "), (None, WHY)]:
        with pytest.raises(ValidationError) as refused:
            _reverse(sale, by, reason)
        assert refused.value.code == "stock.reason_required"
    assert _total(shelf, pumba) == Decimal("-150")


def test_reversal_of_another_shops_line_refused(shop_a: Shop, shop_b: Shop, side_b: Side, staff_a: StaffMember) -> None:
    # T1: shop B's line inside shop A's visit, or shop A's person fixing shop B's line, is a bug in the calling code: a
    # server error, and nothing written.
    theirs = _product(shop_b, side_b, "Pumba ya mahindi")
    their_sale = _post(MovementType.SALE, StockLine(_place(shop_b, side_b), theirs, Decimal("-5")))
    with shop_context(shop_a), pytest.raises(ShopMismatch):
        reverse_movement(their_sale, reason=WHY, by=staff_a)
    with pytest.raises(ShopMismatch):
        _reverse(their_sale, staff_a)
    with shop_context(shop_b):
        assert StockMovement.objects.count() == 1


def test_reversed_once_in_the_database(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # The last guard: a second reversal of one line, written past the service, is refused by PostgreSQL.
    sale = _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
    fix = _reverse(sale, staff_a)
    with shop_context(pumba.shop), pytest.raises(IntegrityError, match="reversed_once"), transaction.atomic():
        StockMovement.objects.create(
            shop=pumba.shop,
            location=shelf,
            product=pumba,
            quantity=Decimal("150"),
            type=MovementType.REVERSAL,
            occurred_at=timezone.now(),
            source_type=fix.source_type,
            source_id=fix.source_id,
            reason=WHY,
            created_by=staff_a,
            reverses=sale,
        )
