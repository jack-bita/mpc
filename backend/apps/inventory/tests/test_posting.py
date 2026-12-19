"""apps/inventory/tests/test_posting.py — posting lines to the stock book, and the totals beside it (02 §7, STK-1).

post_movements is the one way stock moves: a sale (SALE-2), a delivery (STK-3), a loss (STK-6) and the opening count
(STK-7) each call it with their lines. Each line is written to the book and added to its total in the same
transaction, so the two can never disagree (S1), and two posts at the same second lose nothing.

The shop: shop A with its Dawa side (side_a) and a second side, Vyakula, each with its one stock place (D2). Pumba ya
mahindi is counted in kg with no lots; a tick dip, in litres, tracks batches. Each test works inside
`shop_context(shop_a)`, as a visit does (CORE-2), but the one with two connections.
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product, write_units
from apps.core.tenancy import NoShopSelected, ShopMismatch, shop_context
from apps.inventory import services
from apps.inventory.models import Batch, MovementType, StockBalance, StockMovement
from apps.inventory.services import StockLine, _add_to_total, find_or_add_batch, post_movements
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side, StockLocation
from apps.shops.services import add_side
from tests.concurrency import in_another_transaction, wait_until_someone_waits_for_me

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products, lots and documents.
DOCUMENT = "test_document"  # a test-only source: the first real documents come with SALE-2, STK-3, STK-6 and STK-7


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
    # The side's one stock place, made with the side (SHOP-2).
    with shop_context(shop):
        return StockLocation.objects.get(side=side, is_default=True)


@pytest.fixture
def pumba(shop_a: Shop, side_a: Side) -> Product:
    return _product(shop_a, side_a, "Pumba ya mahindi")


@pytest.fixture
def dip(shop_a: Shop, side_a: Side) -> Product:
    return _product(shop_a, side_a, "Dawa ya kuogesha 1 L", unit="L", tracks_batches=True)


@pytest.fixture
def shelf(shop_a: Shop, side_a: Side) -> StockLocation:
    return _place(shop_a, side_a)


def _batch(product: Product, lot: str = "LT-1") -> Batch:
    with shop_context(product.shop):
        return find_or_add_batch(
            product, lot_number=lot, expiry_date=dt.date(2027, 6, 30), received_at=timezone.now(), by=None
        )


def _post(
    type: MovementType, *lines: StockLine, by: StaffMember | None = None, reason: str = ""
) -> list[StockMovement]:
    # post_movements as a document would call it, from a made-up document, now.
    with shop_context(lines[0].product.shop):
        return post_movements(
            type=type,
            lines=lines,
            source_type=DOCUMENT,
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=by,
            reason=reason,
        )


def _total(place: StockLocation, product: Product, batch: Batch | None = None) -> Decimal:
    with shop_context(product.shop):
        return StockBalance.objects.get(location=place, product=product, batch=batch).quantity


def _book(place: StockLocation, product: Product, batch: Batch | None = None) -> list[Decimal]:
    # The book's lines of one total, oldest first (ids are time-ordered, UUIDv7).
    with shop_context(product.shop):
        rows = StockMovement.objects.filter(location=place, product=product, batch=batch).order_by("id")
        return [row.quantity for row in rows]


# --- a line and its total -------------------------------------------------------------------------------------------


def test_post_writes_the_line_and_its_total(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # The lorry brings 10 bags: +500 kg in the book, and the total says 500.
    [line] = _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500"), unit_cost=Decimal("1100")), by=staff_a)
    assert _book(shelf, pumba) == [Decimal("500")]
    assert _total(shelf, pumba) == Decimal("500")
    # The line keeps what its document gave it (T4).
    assert (line.type, line.unit_cost, line.source_type, line.created_by_id) == (
        MovementType.RECEIPT,
        Decimal("1100"),
        DOCUMENT,
        staff_a.pk,
    )


def test_post_adds_to_the_same_total(pumba: Product, shelf: StockLocation) -> None:
    # A sale of 3 bags takes 150 kg from the same total: one row, never one per line.
    _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")))
    _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-150")))
    assert _total(shelf, pumba) == Decimal("350")
    with shop_context(pumba.shop):
        assert StockBalance.objects.filter(product=pumba).count() == 1


def test_totals_kept_per_place_product_and_batch(
    pumba: Product, dip: Product, shelf: StockLocation, shop_a: Shop
) -> None:
    # Each place, product and lot has its own total: Vyakula's pumba is not Dawa's, lot 1 is not lot 2.
    with shop_context(shop_a):
        foods = add_side(shop=shop_a, code="F", name="Vyakula", by=None)
    other_shelf = _place(shop_a, foods)
    one, two = _batch(dip, "LT-1"), _batch(dip, "LT-2")
    _post(
        MovementType.RECEIPT,
        StockLine(shelf, pumba, Decimal("500")),
        StockLine(other_shelf, pumba, Decimal("200")),
        StockLine(shelf, dip, Decimal("20"), batch=one),
        StockLine(shelf, dip, Decimal("5"), batch=two),
    )
    assert _total(shelf, pumba) == Decimal("500")
    assert _total(other_shelf, pumba) == Decimal("200")
    assert _total(shelf, dip, one) == Decimal("20")
    assert _total(shelf, dip, two) == Decimal("5")


def test_below_zero_is_allowed(pumba: Product, shelf: StockLocation) -> None:
    # D10: the stock number never blocks a real sale. A sale before the delivery is booked leaves −50 kg; the warning
    # and the flag come with SALE-2 and STK-9.
    _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-50")))
    assert _total(shelf, pumba) == Decimal("-50")


def test_every_line_checked_before_any_is_written(pumba: Product, dip: Product, shelf: StockLocation) -> None:
    # Every line's rules are checked first: the second line is refused, so the first is never written at all.
    with pytest.raises(ValidationError):
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")), StockLine(shelf, dip, Decimal("5")))
    with shop_context(pumba.shop):
        assert not StockMovement.objects.exists()
        assert not StockBalance.objects.exists()


def test_document_lines_saved_together(pumba: Product, shelf: StockLocation, monkeypatch: pytest.MonkeyPatch) -> None:
    # One document, one transaction (03 §5.5): the first line and its total are written, then the second line's total
    # fails in the database (as a lost connection would). Neither line, nor either total, is kept.
    real = services._add_to_total
    calls: list[int] = []

    def fails_second(line: StockLine) -> None:
        calls.append(1)
        if len(calls) == 2:
            raise DatabaseError("the connection went away")
        real(line)

    monkeypatch.setattr(services, "_add_to_total", fails_second)
    with pytest.raises(DatabaseError):
        _post(
            MovementType.RECEIPT,
            StockLine(shelf, pumba, Decimal("500")),
            StockLine(shelf, pumba, Decimal("200")),
        )
    assert len(calls) == 2
    with shop_context(pumba.shop):
        assert not StockMovement.objects.exists()
        assert not StockBalance.objects.exists()


# --- the rules a line keeps -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("type", "quantity"),
    [
        (MovementType.OPENING, "-1"),
        (MovementType.RECEIPT, "-1"),
        (MovementType.SALE_RETURN, "-1"),
        (MovementType.SALE, "1"),
        (MovementType.LOSS, "1"),
    ],
)
def test_sign_follows_type(
    pumba: Product, shelf: StockLocation, staff_a: StaffMember, type: MovementType, quantity: str
) -> None:
    # A delivery never takes stock away, a sale never adds it.
    with pytest.raises(ValidationError) as refused:
        _post(type, StockLine(shelf, pumba, Decimal(quantity)), by=staff_a, reason="kwa mfano")
    assert refused.value.code == "stock.wrong_sign"


@pytest.mark.parametrize("quantity", ["4", "-4"])
def test_count_adjustment_goes_either_way(
    pumba: Product, shelf: StockLocation, staff_a: StaffMember, quantity: str
) -> None:
    # A count finds more or less than the book says.
    _post(MovementType.COUNT_ADJUSTMENT, StockLine(shelf, pumba, Decimal(quantity)), by=staff_a, reason="hesabu")
    assert _total(shelf, pumba) == Decimal(quantity)


def test_zero_refused(pumba: Product, shelf: StockLocation) -> None:
    # A line that moves nothing says nothing.
    with pytest.raises(ValidationError) as refused:
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("0")))
    assert refused.value.code == "stock.quantity_zero"


@pytest.mark.parametrize(
    "quantity",
    [Decimal("0.0005"), Decimal("-0.1875"), Decimal("100000000000"), Decimal("NaN"), Decimal("Infinity"), 1.5, 5],
)
def test_quantity_has_at_most_three_places(pumba: Product, shelf: StockLocation, quantity: object) -> None:
    # Rule 3 and S1: a quantity is a Decimal with at most 3 places, as the column keeps (03 §9). PostgreSQL would round
    # a 4th place itself, the line alone and the total only after its adding, so the two would drift apart: +0.0005 kept
    # as +0.001, then −0.0005 as −0.001, a book of 0 and a total of 0.001. 1.5 bags of a 0.125 kg packet is −0.1875: the
    # document rounds it with the shared function first (ADR-0024). A float or an int is refused too, and so is a size
    # past the column's top, or no number at all.
    with pytest.raises(ValidationError) as refused:
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, quantity))  # type: ignore[arg-type]
    assert refused.value.code == "stock.quantity_invalid"
    with shop_context(pumba.shop):
        assert not StockMovement.objects.exists()


def test_three_places_kept_exactly(pumba: Product, shelf: StockLocation) -> None:
    # The finest a column keeps: 0.001 kg in and out, the book and its total both 0, never apart.
    _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("0.001")))
    _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-0.0010")))
    assert _book(shelf, pumba) == [Decimal("0.001"), Decimal("-0.001")]
    assert _total(shelf, pumba) == Decimal("0")


@pytest.mark.parametrize("type", [MovementType.LOSS, MovementType.COUNT_ADJUSTMENT])
def test_reason_required_for_loss_adjustment_reversal(
    pumba: Product, shelf: StockLocation, staff_a: StaffMember, type: MovementType
) -> None:
    # S4: a loss and an adjustment say why, and who. Spaces alone are no reason; the system alone is no name. (A
    # reversal's own case is in test_reversal.py.)
    line = StockLine(shelf, pumba, Decimal("-2"))
    for by, reason in [(staff_a, ""), (staff_a, "   "), (None, "mfuko ulipasuka")]:
        with pytest.raises(ValidationError) as refused:
            _post(type, line, by=by, reason=reason)
        assert refused.value.code == "stock.reason_required"
    [kept] = _post(type, line, by=staff_a, reason="  mfuko ulipasuka ")
    assert kept.reason == "mfuko ulipasuka"


def test_every_field_checked_before_the_database(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # Each field the line writes is checked by the service with our own code, never left to the database's error: a
    # type R1 doesn't post yet (a transfer is R2's), a reason longer than its column (STK-6's loss reason is typed by a
    # person), a document's code longer than its column, a buying price past the column's top.
    line = StockLine(shelf, pumba, Decimal("-2"))
    cases: list[tuple[dict[str, object], str]] = [
        ({"type": "transfer_out"}, "stock.type_unknown"),
        ({"type": MovementType.LOSS, "reason": "x" * 501}, "stock.reason_too_long"),
        ({"type": MovementType.SALE, "source_type": "a" * 41}, "stock.source_type_invalid"),
        (
            {"type": MovementType.SALE, "lines": [StockLine(shelf, pumba, Decimal("-2"), unit_cost=Decimal(10**12))]},
            "stock.cost_invalid",
        ),
    ]
    for given, code in cases:
        values: dict[str, object] = {
            "lines": [line],
            "source_type": DOCUMENT,
            "source_id": uuid.uuid7(),
            "occurred_at": timezone.now(),
            "by": staff_a,
            "reason": "mfuko ulipasuka",
        }
        values.update(given)
        with shop_context(pumba.shop), pytest.raises(ValidationError) as refused:
            post_movements(**values)  # type: ignore[arg-type]
        assert refused.value.code == code, given
    # 500 letters, the column's own length, are kept.
    [kept] = _post(MovementType.LOSS, line, by=staff_a, reason="x" * 500)
    assert len(kept.reason) == 500


def test_no_lines_post_nothing(shop_a: Shop) -> None:
    # A document with no stock in it (a sale of a service only, R2) may call with no lines: nothing is written, and
    # nothing is locked.
    with shop_context(shop_a):
        assert (
            post_movements(
                type=MovementType.SALE,
                lines=[],
                source_type=DOCUMENT,
                source_id=uuid.uuid7(),
                occurred_at=timezone.now(),
                by=None,
            )
            == []
        )
        assert not StockMovement.objects.exists()


def test_no_lines_still_need_the_shop_open(shop_a: Shop, staff_b: StaffMember) -> None:
    # A document with no stock lines writes nothing, but the service still fails closed (T1, CORE-2): with no shop open
    # it refuses, and so does a person of another shop, as for a document with lines.
    def nothing(by: StaffMember | None) -> list[StockMovement]:
        return post_movements(
            type=MovementType.SALE,
            lines=[],
            source_type=DOCUMENT,
            source_id=uuid.uuid7(),
            occurred_at=timezone.now(),
            by=by,
        )

    with pytest.raises(NoShopSelected):
        nothing(None)
    with shop_context(shop_a), pytest.raises(ShopMismatch):
        nothing(staff_b)


def test_cost_whole_above_zero(pumba: Product, shelf: StockLocation) -> None:
    # A line's buying price is copied from a whole-shilling price (CAT-2, D11): anything else is a bug upstream.
    with pytest.raises(ValidationError) as refused:
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500"), unit_cost=Decimal("1100.50")))
    assert refused.value.code == "stock.cost_invalid"


def test_batch_required_for_batch_tracked_product(dip: Product, shelf: StockLocation) -> None:
    # S3: a drug's line names its lot, or nobody knows which box sold.
    with pytest.raises(ValidationError) as refused:
        _post(MovementType.RECEIPT, StockLine(shelf, dip, Decimal("5")))
    assert refused.value.code == "stock.batch_required"


def test_batch_refused_for_product_without_batches(pumba: Product, dip: Product, shelf: StockLocation) -> None:
    # S3 the other way: pumba has no lots, so a line of it naming one is a bug.
    with pytest.raises(ValidationError) as refused:
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("5"), batch=_batch(dip)))
    assert refused.value.code == "stock.batch_not_tracked"


def test_batch_of_another_product_refused(dip: Product, shop_a: Shop, side_a: Side, shelf: StockLocation) -> None:
    # The wormer's lot on a line of the tick dip would count the dip's stock in the wormer's lot.
    wormer = _product(shop_a, side_a, "Dawa ya minyoo", unit="L", tracks_batches=True)
    with pytest.raises(ValidationError) as refused:
        _post(MovementType.RECEIPT, StockLine(shelf, dip, Decimal("5"), batch=_batch(wormer)))
    assert refused.value.code == "stock.batch_other_product"


def test_reversal_not_posted_here(pumba: Product, shelf: StockLocation, staff_a: StaffMember) -> None:
    # A reversal names the line it fixes, so it has its own service (reverse_movement): a bug if sent here.
    with pytest.raises(ValueError, match="reverse_movement"):
        _post(MovementType.REVERSAL, StockLine(shelf, pumba, Decimal("5")), by=staff_a, reason="kosa")


def test_another_shops_rows_refused(
    pumba: Product, dip: Product, shelf: StockLocation, shop_b: Shop, side_b: Side, staff_b: StaffMember
) -> None:
    # T1: shop B's place, product, lot or person on a line of shop A is a bug in the calling code: a server error, and
    # nothing written.
    theirs = _product(shop_b, side_b, "Pumba ya mahindi")
    their_dip = _product(shop_b, side_b, "Dawa ya kuogesha 1 L", unit="L", tracks_batches=True)
    their_shelf = _place(shop_b, side_b)
    for line, by in [
        (StockLine(their_shelf, pumba, Decimal("5")), None),
        (StockLine(shelf, theirs, Decimal("5")), None),
        (StockLine(shelf, dip, Decimal("5"), batch=_batch(their_dip)), None),
        (StockLine(shelf, pumba, Decimal("5")), staff_b),
    ]:
        with shop_context(pumba.shop), pytest.raises(ShopMismatch):
            post_movements(
                type=MovementType.RECEIPT,
                lines=[line],
                source_type=DOCUMENT,
                source_id=uuid.uuid7(),
                occurred_at=timezone.now(),
                by=by,
            )
    with shop_context(pumba.shop):
        assert not StockMovement.objects.exists()


# --- the database, the last guard -----------------------------------------------------------------------------------


def test_stock_movement_update_fails_in_database(pumba: Product, shelf: StockLocation) -> None:
    # T2: a line of the book is never changed or deleted, whatever sends the change: PostgreSQL itself refuses.
    [line] = _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")))
    with shop_context(pumba.shop):
        with pytest.raises(IntegrityError), transaction.atomic():
            StockMovement.objects.filter(pk=line.pk).update(quantity=Decimal("5000"))
        with pytest.raises(IntegrityError), transaction.atomic():
            StockMovement.objects.filter(pk=line.pk).delete()


def test_stock_balance_never_deleted(pumba: Product, shelf: StockLocation) -> None:
    # Rule 7: a total that reaches 0 stays, at 0.
    _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")))
    with shop_context(pumba.shop), pytest.raises(IntegrityError, match="never deleted"), transaction.atomic():
        StockBalance.objects.filter(product=pumba).delete()


def test_database_keeps_the_sign_and_the_reason(pumba: Product, shelf: StockLocation) -> None:
    # Past the service, the table's own rules still refuse a sale that adds stock and a loss with no reason or name.
    with shop_context(pumba.shop):
        values = {
            "shop": pumba.shop,
            "location": shelf,
            "product": pumba,
            "occurred_at": timezone.now(),
            "source_type": DOCUMENT,
            "source_id": uuid.uuid7(),
        }
        with pytest.raises(IntegrityError, match="sign_follows_type"), transaction.atomic():
            StockMovement.objects.create(type=MovementType.SALE, quantity=Decimal("5"), **values)
        with pytest.raises(IntegrityError, match="reason_and_name"), transaction.atomic():
            StockMovement.objects.create(type=MovementType.LOSS, quantity=Decimal("-5"), **values)


# --- two at once ----------------------------------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first_ever", [False, True])
def test_two_posts_at_once_lose_nothing(shop_a: Shop, side_a: Side, first_ever: bool) -> None:
    # Two laptops sell pumba from the same shelf at the same second. The second waits for the first (on the product's
    # lock, then the total's row), then adds its own to what the first left: 500 − 50 − 20 = 430, never 480 or 450 (a
    # lost update). With `first_ever`, neither finds a total yet. The total's own guard, apart from the lock, is the
    # next test's.
    write_units()  # a transaction test runs after tests that empty every table, units included (write_units)
    pumba = _product(shop_a, side_a, "Pumba ya mahindi")
    shelf = _place(shop_a, side_a)
    start = Decimal("0") if first_ever else Decimal("500")
    if not first_ever:
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, start))

    def second() -> object:
        return _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-20")))

    with transaction.atomic():
        _post(MovementType.SALE, StockLine(shelf, pumba, Decimal("-50")))
        thread, ended = in_another_transaction(second)
        # The first holds the product's lock until it commits: the second must be waiting for it now.
        wait_until_someone_waits_for_me()
    thread.join()
    assert not isinstance(ended[0], BaseException), ended[0]
    assert _total(shelf, pumba) == start - Decimal("70")


def test_total_added_in_the_database(pumba: Product, shelf: StockLocation) -> None:
    # The total's own guard, pinned by its SQL: the adding is one UPDATE … SET quantity = quantity + …, done by
    # PostgreSQL, and the total is never read first. "Read 500, write 450" would lose a sale that lands in between. A
    # race test can't catch that alone, as two guards before it make a second sale wait anyway (the product's lock, and
    # the insert, which waits on a total another transaction is changing); this one keeps the third. A private
    # function, tested alone on purpose: it is the lesson's own guard.
    _post(MovementType.RECEIPT, StockLine(shelf, pumba, Decimal("500")))
    table = StockBalance._meta.db_table
    with shop_context(pumba.shop), CaptureQueriesContext(connection) as queries:
        _add_to_total(StockLine(shelf, pumba, Decimal("-50")))
    sql = [query["sql"] for query in queries.captured_queries]
    assert not [q for q in sql if q.startswith("SELECT") and table in q], sql
    [update] = [q for q in sql if q.startswith("UPDATE")]
    assert f'"quantity" = ("{table}"."quantity" + ' in update, update
    assert _total(shelf, pumba) == Decimal("450")
