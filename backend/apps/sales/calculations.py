"""apps/sales/calculations.py — a sale's sums: pure, with no database, no clock and no settings (SALE-1, 02 §9, 03 §8).

A line, a bargain and a sale, as the counter works them out offline and the server works them out again:

    1 bag,    list 65,000, floor 60,000, agreed 61,000  → line 61,000, discount 4,000, bargained
    1 bag,    agreed 59,000                              → line 59,000, needs a manager's PIN (below the floor)
    0.35 kg,  list 1,400, agreed 1,310                   → 0.35 × 1,310 = 458.5 → line 459, discount 490 − 459 = 31
    the sale: total 61,459, paid 40,000                  → credit 21,459

The TypeScript twin is frontend/src/lib/sale.ts. Both pass shared/test-vectors/sale.json, so a sale comes to the same
shilling on both sides; if it didn't, the pushed sale would be flagged as a total mismatch (SALE-15). A new case goes in
that book, never in one side's tests alone.

The rounding step is an argument, never read here: the caller reads the setting money.rounding_step, and SALE-2 copies
it onto the sale (T4), so a sale's totals can be worked out again years later, whatever the setting says then.

A wrong input (a quantity of 0, a negative price, more paid than the total) is a bug in the caller, never a person's
mistake: the screen and the document check what a person typed first. So it raises ValueError, with no error code.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from enum import StrEnum

from apps.core.numbers import fit_money, fit_quantity, round_money

# Enough digits for any product here, whatever the caller's thread has set: every input is first checked to fit its
# column (_column), so a quantity has at most 14 digits and a price 14, their product at most 28, and Python's default
# keeps 28 only if nobody lowered it. A product cut short would round wrong, as numbers.py explains, and the laptop,
# whose big.js multiplies exactly, would round it right: the two would disagree (SALE-1's review).
_EXACT = Context(prec=40)


class PriceCheck(StrEnum):
    """What an agreed price is, beside its list price and floor (02 §9, M5)."""

    LIST = "list"  # the list price itself
    BARGAINED = "bargained"  # below the list, down to the floor: allowed, the discount kept with the writer's name
    BELOW_FLOOR = "below_floor"  # under the floor: needs a manager's approval on the line (E2)
    ABOVE_LIST = "above_list"  # more than the list price: told, not refused; SALE-3 decides what the screen does


@dataclass(frozen=True)
class LineSums:
    """One line's three amounts, each with two places. list_amount − discount = line_total, always."""

    list_amount: Decimal
    line_total: Decimal
    discount: Decimal


@dataclass(frozen=True)
class SaleTotals:
    """A sale's totals (02 §9): list_total − discount_total = total, and paid + credit = total."""

    list_total: Decimal
    discount_total: Decimal
    total: Decimal
    paid: Decimal
    credit: Decimal


def _column(value: Decimal, fit: Callable[[Decimal], Decimal]) -> Decimal:
    # Every input as its column holds it, or refused: a float, NaN, more places than the column (0.0005 kg, 1.005
    # shillings) or more digits. The caller passes values read from the columns or parsed from text (ADR-0024), so a
    # refusal here is a bug of the caller's, found at once, never a sum the laptop and the server work out differently.
    if not isinstance(value, Decimal):
        # numbers.py refuses a float the same way: it has already lost the exact value.
        raise TypeError(f"{value!r} is not a Decimal: money and quantities are never floats.")
    return fit(value)


def _price(value: Decimal) -> Decimal:
    price = _column(value, fit_money)
    if price < 0:
        raise ValueError(f"A price can't be below zero, not {price}.")
    return price


def line_sums(quantity: Decimal, list_price: Decimal, unit_price: Decimal, step: Decimal) -> LineSums:
    """A line's list amount, total and discount: each amount rounded to the step, then the discount between them."""
    quantity = _column(quantity, fit_quantity)
    list_price, unit_price = _price(list_price), _price(unit_price)
    if not isinstance(step, Decimal):
        raise TypeError(f"{step!r} is not a Decimal: a rounding step is never a float.")
    if quantity <= 0:
        raise ValueError(f"A line's quantity must be above zero, not {quantity}.")

    with localcontext(_EXACT):
        # Each line is rounded on its own, before the lines are added: a receipt's lines must add up to its total, so
        # two lines of 458.5 are 459 + 459 = 918, never 917 (03 §8). round_money is the one rounding rule (ADR-0024).
        line_total = round_money(quantity * unit_price, step)
        # The list amount is rounded the same way, and the discount is what lies between the two (Jack: A, 02 v1.83).
        # (list − unit) × quantity would leave half a shilling on 0.35 kg: 90 × 0.35 = 31.5, and 490 − 31.5 ≠ 459.
        list_amount = round_money(quantity * list_price, step)
        # Below zero when the price is above the list: the three numbers still agree.
        discount = list_amount - line_total

    return LineSums(list_amount=list_amount, line_total=line_total, discount=discount)


def price_check(list_price: Decimal, floor_price: Decimal | None, unit_price: Decimal) -> PriceCheck:
    """Whether an agreed price is the list price, a bargain, below the floor or above the list (E2).

    It reads prices for one unit, never totals, so a weighed line is checked as a bag is.
    """
    # An empty floor means no bargaining (02 §9): the floor is the list price itself, so any lower price needs an
    # approval.
    list_price, unit_price = _price(list_price), _price(unit_price)
    floor = list_price if floor_price is None else _price(floor_price)
    if floor > list_price:
        # P2: floor ≤ jumla ≤ retail, a rule of the price rows (CAT-2). A floor above the list is a bug in the caller.
        raise ValueError(f"A floor of {floor} is above the list price {list_price}.")

    if unit_price > list_price:
        return PriceCheck.ABOVE_LIST
    if unit_price == list_price:
        return PriceCheck.LIST
    if unit_price >= floor:
        return PriceCheck.BARGAINED
    return PriceCheck.BELOW_FLOOR


def sale_totals(lines: Iterable[LineSums], paid: Decimal) -> SaleTotals:
    """A sale's totals from its lines' sums, and its credit: what is not paid."""
    lines = list(lines)
    paid = _column(paid, fit_money)

    # Plain sums, never rounded again: each line was rounded already. fit_money writes each with two places, as a
    # money column holds it, so a sale with no lines is 0.00, and refuses a total past the column.
    with localcontext(_EXACT):
        list_total = fit_money(sum((line.list_amount for line in lines), Decimal(0)))
        discount_total = fit_money(sum((line.discount for line in lines), Decimal(0)))
        total = fit_money(sum((line.line_total for line in lines), Decimal(0)))

        # paid is the sum of the sale's allocations (SALE-2). An overpay's change is given back before the payment is
        # allocated (MONEY-4, E3), so paid never passes the total.
        if paid < 0:
            raise ValueError(f"Paid can't be below zero, not {paid}.")
        if paid > total:
            raise ValueError(f"Paid {paid} is more than the total {total}.")
        credit = total - paid

    return SaleTotals(list_total=list_total, discount_total=discount_total, total=total, paid=paid, credit=credit)
