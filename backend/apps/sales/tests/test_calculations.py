"""apps/sales/tests/test_calculations.py — a sale's sums (SALE-1): E2, the kilo line, credit, and the wrong inputs.

The shared answer book (shared/test-vectors/sale.json) holds the cases both languages must agree on; these tests name
the worked example and the rules, and try what the book can't: inputs that must raise, and a property over many sales.
"""

from collections.abc import Callable
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from apps.sales.calculations import LineSums, PriceCheck, line_sums, price_check, sale_totals

ONE = Decimal("1")
# A line at the top of a money column: two of them add up past it.
BIG_LINE = LineSums(
    list_amount=Decimal("999999999999.00"), line_total=Decimal("999999999999.00"), discount=Decimal("0.00")
)


def test_e2_bargain_allowed() -> None:
    # E2: a bag lists at 65,000 retail, floor 60,000. At 61,000 the bargain is allowed, and the 4,000 is kept.
    sums = line_sums(ONE, Decimal("65000"), Decimal("61000"), ONE)

    assert (sums.line_total, sums.discount) == (Decimal("61000.00"), Decimal("4000.00"))
    assert price_check(Decimal("65000"), Decimal("60000"), Decimal("61000")) is PriceCheck.BARGAINED


def test_e2_below_floor_needs_approval() -> None:
    assert price_check(Decimal("65000"), Decimal("60000"), Decimal("59000")) is PriceCheck.BELOW_FLOOR
    # The floor itself is still a bargain: "down to the floor" (02 §6).
    assert price_check(Decimal("65000"), Decimal("60000"), Decimal("60000")) is PriceCheck.BARGAINED


def test_no_floor_means_no_bargaining() -> None:
    # An empty floor (02 §9): the list price, or an approval.
    assert price_check(Decimal("65000"), None, Decimal("65000")) is PriceCheck.LIST
    assert price_check(Decimal("65000"), None, Decimal("64999")) is PriceCheck.BELOW_FLOOR


def test_weighed_line_rounded_half_up() -> None:
    # 0.35 kg × 1,310 = 458.5 → 459, where floats give 458.4999… → 458; the list 490, so the discount is 31, whole.
    sums = line_sums(Decimal("0.35"), Decimal("1400"), Decimal("1310"), ONE)

    assert sums == LineSums(list_amount=Decimal("490.00"), line_total=Decimal("459.00"), discount=Decimal("31.00"))


# Quantities as the column holds them (three places), whole-shilling prices, and the steps a shop may choose.
QUANTITIES = st.decimals(min_value=Decimal("0.001"), max_value=Decimal("1000"), places=3)
PRICES = st.integers(min_value=0, max_value=2_000_000).map(Decimal)
STEPS = st.sampled_from([Decimal("1"), Decimal("50"), Decimal("100")])
LINES = st.lists(st.tuples(QUANTITIES, PRICES, PRICES), max_size=8)


@given(lines=LINES, step=STEPS)
def test_list_minus_discount_is_total(lines: list[tuple[Decimal, Decimal, Decimal]], step: Decimal) -> None:
    # Jack's A (02 v1.83): on every line and every sale, list − discount = total, and every amount is whole shillings.
    sums = [line_sums(quantity, list_price, unit_price, step) for quantity, list_price, unit_price in lines]
    totals = sale_totals(sums, Decimal(0))

    for line in sums:
        assert line.list_amount - line.discount == line.line_total
        assert line.discount == line.discount.to_integral_value()
    assert totals.list_total - totals.discount_total == totals.total
    # Each line rounded first, then added: the total is its lines' sum, never rounded again.
    assert totals.total == sum((line.line_total for line in sums), Decimal(0))


def test_credit_is_what_is_not_paid() -> None:
    # The story: a bag at 61,000 and 0.35 kg at 1,310; 40,000 paid in cash, the rest on credit.
    sums = [
        line_sums(ONE, Decimal("65000"), Decimal("61000"), ONE),
        line_sums(Decimal("0.35"), Decimal("1400"), Decimal("1310"), ONE),
    ]

    totals = sale_totals(sums, Decimal("40000"))

    # As text: the two places are what is stored and shown.
    assert (str(totals.total), str(totals.paid), str(totals.credit)) == ("61459.00", "40000.00", "21459.00")
    assert totals.paid + totals.credit == totals.total


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: line_sums(Decimal("0"), ONE, ONE, ONE), id="quantity_zero"),
        pytest.param(lambda: line_sums(Decimal("-1"), ONE, ONE, ONE), id="quantity_below_zero"),
        pytest.param(lambda: line_sums(Decimal("NaN"), ONE, ONE, ONE), id="quantity_not_a_number"),
        pytest.param(lambda: line_sums(ONE, Decimal("-1"), ONE, ONE), id="list_price_below_zero"),
        pytest.param(lambda: line_sums(ONE, ONE, Decimal("-1"), ONE), id="unit_price_below_zero"),
        pytest.param(lambda: line_sums(ONE, ONE, ONE, Decimal("0")), id="step_zero"),
        pytest.param(lambda: price_check(Decimal("100"), Decimal("120"), Decimal("110")), id="floor_above_list"),
        pytest.param(lambda: price_check(Decimal("100"), Decimal("-1"), Decimal("110")), id="floor_below_zero"),
        pytest.param(lambda: price_check(Decimal("100"), None, Decimal("Infinity")), id="price_not_a_number"),
        pytest.param(lambda: sale_totals([], Decimal("-1")), id="paid_below_zero"),
        pytest.param(lambda: sale_totals([], Decimal("1")), id="paid_above_total"),
        pytest.param(lambda: sale_totals([], Decimal("NaN")), id="paid_not_a_number"),
        # More places than the column holds: the laptop and the server could work such a value out differently.
        pytest.param(lambda: line_sums(Decimal("0.0005"), ONE, ONE, ONE), id="quantity_finer_than_its_column"),
        pytest.param(lambda: line_sums(ONE, Decimal("1.005"), ONE, ONE), id="price_finer_than_a_cent"),
        pytest.param(lambda: price_check(ONE, None, Decimal("0.995")), id="agreed_price_finer_than_a_cent"),
        pytest.param(lambda: sale_totals([], Decimal("0.001")), id="paid_finer_than_a_cent"),
        # Past the column: 999,999,999,999.99 rounds to 1,000,000,000,000.00, fifteen digits.
        pytest.param(lambda: line_sums(ONE, Decimal("999999999999.99"), ONE, ONE), id="line_past_the_column"),
        pytest.param(lambda: sale_totals([BIG_LINE, BIG_LINE], Decimal(0)), id="sale_past_the_column"),
    ],
)
def test_wrong_inputs_raise(call: Callable[[], object]) -> None:
    # A wrong input is a bug in the caller, never a person's mistake: ValueError, with no error code.
    with pytest.raises(ValueError):
        call()


def test_whole_amounts_with_extra_zeros_kept() -> None:
    # 40000.000 is whole, so it is kept as 40000.00 (MONEY-1's review): only places that hold something are refused.
    totals = sale_totals(
        [line_sums(Decimal("1.0000"), Decimal("40000.000"), Decimal("40000"), ONE)], Decimal("40000.000")
    )

    assert (str(totals.total), str(totals.paid), str(totals.credit)) == ("40000.00", "40000.00", "0.00")


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: line_sums(0.35, ONE, ONE, ONE), id="quantity"),  # type: ignore[arg-type]
        pytest.param(lambda: line_sums(ONE, 1400.0, ONE, ONE), id="price"),  # type: ignore[arg-type]
        pytest.param(lambda: line_sums(ONE, ONE, ONE, 1.0), id="step"),  # type: ignore[arg-type]
        pytest.param(lambda: sale_totals([], 0.0), id="paid"),  # type: ignore[arg-type]
    ],
)
def test_float_refused(call: Callable[[], object]) -> None:
    # A float has already lost the exact value (0.35 is 0.34999…): refused by name, as numbers.py refuses (ADR-0024).
    with pytest.raises(TypeError, match="never"):
        call()
