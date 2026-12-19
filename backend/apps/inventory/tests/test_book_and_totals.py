"""apps/inventory/tests/test_book_and_totals.py — the stock book and its totals always agree (S1), on the shop's own
worked example (E1) and on many random weeks (STK-1).

E1 is a week of pumba ya mahindi, counted in kg and sold by the 50 kg bag and by the kilo (02 §17, E1): opened at 20
bags, 3 bags and 12.5 kg sold, 10 bags delivered, 2 kg spilled. The book has five lines and the total says 1,335.5 kg,
which the laptop shows as "mifuko 26 + kilo 35.5" (formatStock, UI-1).

The random weeks are Hypothesis's (03 §11): it makes up a list of lines, of every type R1 posts, on two shelves, for
pumba and two lots of a tick dip, with fixes of lines among them, posts them, then checks that every total equals the
sum of its lines. When a week breaks the rule, Hypothesis shrinks it to the shortest one that still does, and keeps it
in backend/.hypothesis/ (not committed), to try it first next time.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

import pytest
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from apps.catalog.models import Product
from apps.catalog.services import StartingSide, add_product
from apps.core.tenancy import shop_context
from apps.inventory.models import EITHER_WAY, STOCK_IN, Batch, MovementType, StockBalance, StockMovement
from apps.inventory.services import StockLine, find_or_add_batch, post_movements, reverse_movement
from apps.people.models import StaffMember
from apps.shops.models import Shop, Side, StockLocation
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10).
DOCUMENT = "test_document"  # a test-only source, as in test_posting.py
# E1's two ways of selling pumba, each a size in the base unit, kg (S2): a selling unit's factor (CAT-2).
BAG = Decimal("50")
KILO = Decimal("1")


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


def _post(type: MovementType, line: StockLine, by: StaffMember, reason: str = "") -> StockMovement:
    [saved] = post_movements(
        type=type,
        lines=[line],
        source_type=DOCUMENT,
        source_id=uuid.uuid7(),
        occurred_at=timezone.now(),
        by=by,
        reason=reason,
    )
    return saved


def test_e1_stock_in_kg_sold_by_bag_and_kg(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> None:
    pumba = _product(shop_a, side_a, "Pumba ya mahindi")
    shelf = _place(shop_a, side_a)
    with shop_context(shop_a):
        # Each line in kg: the selling unit's count times its size (S2).
        _post(MovementType.OPENING, StockLine(shelf, pumba, 20 * BAG), staff_a)  # +1,000
        _post(MovementType.SALE, StockLine(shelf, pumba, -3 * BAG), staff_a)  # −150
        _post(MovementType.SALE, StockLine(shelf, pumba, -Decimal("12.5") * KILO), staff_a)  # −12.5
        _post(MovementType.RECEIPT, StockLine(shelf, pumba, 10 * BAG), staff_a)  # +500
        _post(MovementType.LOSS, StockLine(shelf, pumba, -2 * KILO), staff_a, reason="mfuko ulipasuka")  # −2
        book = StockMovement.objects.filter(product=pumba).aggregate(total=Sum("quantity"))["total"]
        total = StockBalance.objects.get(location=shelf, product=pumba, batch=None).quantity
        lines = StockMovement.objects.filter(product=pumba).count()
    assert lines == 5
    assert total == book == Decimal("1335.5")
    # 26 bags + 35.5 kg: what the laptop shows, the biggest unit first (02 §15).
    assert divmod(total, BAG) == (Decimal("26"), Decimal("35.5"))


# --- many random weeks ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class World:
    # What every random week posts on: two shelves (Dawa and Vyakula), pumba with no lots, a tick dip with two, and the
    # person who records the lines that need a name (S4). Six totals in all: 2 shelves × (pumba, dip's lot 1, lot 2).
    keys: list[tuple[StockLocation, Product, Batch | None]]
    by: StaffMember


@pytest.fixture
def world(shop_a: Shop, side_a: Side, staff_a: StaffMember) -> World:
    with shop_context(shop_a):
        foods = add_side(shop=shop_a, code="F", name="Vyakula", by=None)
    pumba = _product(shop_a, side_a, "Pumba ya mahindi")
    dip = _product(shop_a, side_a, "Dawa ya kuogesha 1 L", unit="L", tracks_batches=True)
    with shop_context(shop_a):
        lots = [
            find_or_add_batch(
                dip, lot_number=lot, expiry_date=dt.date(2027, 6, 30), received_at=timezone.now(), by=None
            )
            for lot in ("LT-1", "LT-2")
        ]
    shelves = [_place(shop_a, side_a), _place(shop_a, foods)]
    keys: list[tuple[StockLocation, Product, Batch | None]] = [(shelf, pumba, None) for shelf in shelves]
    keys += [(shelf, dip, lot) for shelf in shelves for lot in lots]
    return World(keys=keys, by=staff_a)


# One line a document posts: its type (every one R1 posts but a reversal, which has its own step), which of the six
# totals, how much (up to 3 places, as the column keeps and the service takes: a 4th place is refused,
# test_quantity_has_at_most_three_places), and for a count, which way.
POSTING = st.tuples(
    st.just("post"),
    st.sampled_from([t for t in MovementType if t != MovementType.REVERSAL]),
    st.integers(min_value=0, max_value=5),
    st.decimals(min_value=Decimal("0.001"), max_value=Decimal("100000"), places=3),
    st.booleans(),
)
# A fix of one of the lines posted so far, picked by number among those not fixed yet.
FIX = st.tuples(st.just("fix"), st.integers(min_value=0, max_value=1000))
WEEK = st.lists(st.one_of(POSTING, FIX), max_size=25)


@settings(
    # 100 weeks a run, Hypothesis's own default, about 25 seconds here: each run of CI tries 100 new ones, so the rule
    # meets thousands of weeks over the card's life, and a week that ever broke it is tried first on that machine.
    max_examples=100,
    # A week is many database writes: no time limit per week, as a busy runner is slow, not wrong.
    deadline=None,
    # The world is made once per test and shared by every week, on purpose: each week's own rows go back at its end.
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(week=WEEK)
def test_balance_always_equals_the_sum(world: World, shop_a: Shop, week: list[tuple[object, ...]]) -> None:
    with shop_context(shop_a), transaction.atomic():
        fixable: list[StockMovement] = []
        for step in week:
            if step[0] == "post":
                _, type, key, amount, outwards = step
                assert isinstance(type, MovementType) and isinstance(key, int) and isinstance(amount, Decimal)
                # The sign its type takes; a count goes the way Hypothesis picked.
                goes_in = type in STOCK_IN or (type in EITHER_WAY and not outwards)
                place, product, batch = world.keys[key]
                line = StockLine(place, product, amount if goes_in else -amount, batch=batch)
                fixable.append(_post(type, line, world.by, reason="wiki ya majaribio"))
            elif fixable:
                _, pick = step
                assert isinstance(pick, int)
                wrong = fixable.pop(pick % len(fixable))
                reverse_movement(wrong, reason="kosa la majaribio", by=world.by)
        # S1: every total equals the sum of its lines, and there is a total for every key with lines, and no other.
        book = {
            (row["location"], row["product"], row["batch"]): row["total"]
            for row in StockMovement.objects.values("location", "product", "batch").annotate(total=Sum("quantity"))
        }
        totals = {(row.location_id, row.product_id, row.batch_id): row.quantity for row in StockBalance.objects.all()}
        assert totals == book
        # This week's rows go back, so the next week starts from an empty book.
        transaction.set_rollback(True)
