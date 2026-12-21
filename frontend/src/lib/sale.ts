// sale.ts — a sale's sums on the device: pure, with no database, no clock and no settings (SALE-1, 02 §9,
// 03 §8). The TypeScript twin of backend/apps/sales/calculations.py: both pass
// shared/test-vectors/sale.json, so a sale worked out offline at the counter and again on the server
// comes to the same shilling; if it didn't, SALE-2 would flag it as a total mismatch.
//
//   1 bag,   list 65,000, floor 60,000, agreed 61,000 → line 61,000, discount 4,000, bargained
//   1 bag,   agreed 59,000                             → needs a manager's PIN (below the floor)
//   0.35 kg, list 1,400, agreed 1,310                  → 458.5 → line 459, discount 490 − 459 = 31
//   the sale: total 61,459, paid 40,000                → credit 21,459
//
// The rounding step is an argument, never read here: the caller reads money.rounding_step from the
// laptop's settings, and the sale keeps the step it used (T4). A wrong input (a quantity of 0, a
// negative price, more paid than the total) is a bug in the caller, never a person's mistake: the
// screen checks what was typed first. So it throws a RangeError, as roundMoney does, with no code.
import type Big from "big.js";

import { Decimal, fit, MONEY_PLACES, QUANTITY_PLACES } from "./decimal";
import { roundMoney } from "./rounding";

/**
 * What an agreed price is, beside its list price and floor (02 §9, M5): the list price itself; a
 * bargain, below the list down to the floor; below the floor, which needs a manager's approval (E2);
 * or above the list, which is told, not refused: the sale screen decides (SALE-3).
 */
export type PriceCheck = "list" | "bargained" | "below_floor" | "above_list";

/** One line's three amounts, two places each: listAmount − discount = lineTotal, always. */
export interface LineSums {
  listAmount: Big;
  lineTotal: Big;
  discount: Big;
}

/** A sale's totals (02 §9): listTotal − discountTotal = total, and paid + credit = total. */
export interface SaleTotals {
  listTotal: Big;
  discountTotal: Big;
  total: Big;
  paid: Big;
  credit: Big;
}

// Every input as its column holds it, or refused: more places than the column (0.0005 kg, 1.005
// shillings) or more digits. The server refuses the same (_column), so a caller's bug is found at once,
// never a sum the two work out differently (SALE-1's review). fit also refuses a JavaScript number, a
// TypeError from big.js's strict mode, as the server refuses a float.
function price(value: Big): Big {
  const kept = fit(value, MONEY_PLACES);
  if (kept.lt("0"))
    throw new RangeError(
      `A price can't be below zero, not ${kept.toString()}.`,
    );
  return kept;
}

/** A line's list amount, total and discount: each amount rounded to the step, then the discount. */
export function lineSums(
  quantity: Big,
  listPrice: Big,
  unitPrice: Big,
  step: Big,
): LineSums {
  const amount = fit(quantity, QUANTITY_PLACES);
  const list = price(listPrice);
  const unit = price(unitPrice);
  if (amount.lte("0"))
    throw new RangeError(
      `A line's quantity must be above zero, not ${quantity.toString()}.`,
    );

  // Each line is rounded on its own, before the lines are added: a receipt's lines must add up to its
  // total, so two lines of 458.5 are 459 + 459 = 918, never 917 (03 §8). roundMoney is the one rule.
  const lineTotal = roundMoney(amount.times(unit), step);
  // The list amount is rounded the same way, and the discount is what lies between the two (Jack: A,
  // 02 v1.83): (list − unit) × quantity would leave half a shilling on 0.35 kg, 90 × 0.35 = 31.5.
  const listAmount = roundMoney(amount.times(list), step);
  // Below zero when the price is above the list: the three numbers still agree.
  const discount = fit(listAmount.minus(lineTotal), MONEY_PLACES);
  return { listAmount, lineTotal, discount };
}

/**
 * Whether an agreed price is the list price, a bargain, below the floor or above the list (E2). It
 * reads prices for one unit, never totals, so a weighed line is checked as a bag is.
 */
export function priceCheck(
  listPrice: Big,
  floorPrice: Big | null,
  unitPrice: Big,
): PriceCheck {
  // An empty floor means no bargaining (02 §9): the floor is the list price itself.
  const list = price(listPrice);
  const unit = price(unitPrice);
  const floor = floorPrice === null ? list : price(floorPrice);
  // P2: floor ≤ jumla ≤ retail, a rule of the price rows (CAT-2): a floor above the list is a bug.
  if (floor.gt(list))
    throw new RangeError(
      `A floor of ${floor.toString()} is above the list price ${list.toString()}.`,
    );

  if (unit.gt(list)) return "above_list";
  if (unit.eq(list)) return "list";
  if (unit.gte(floor)) return "bargained";
  return "below_floor";
}

function added(amounts: Big[]): Big {
  // Plain sums, never rounded again: each line was rounded already. fit writes the sum as a money
  // column holds it, and refuses one past the column, as the server's fit_money does.
  return fit(
    amounts.reduce<Big>((sum, amount) => sum.plus(amount), new Decimal("0")),
    MONEY_PLACES,
  );
}

/** A sale's totals from its lines' sums, and its credit: what is not paid. */
export function saleTotals(lines: readonly LineSums[], paid: Big): SaleTotals {
  const listTotal = added(lines.map((line) => line.listAmount));
  const discountTotal = added(lines.map((line) => line.discount));
  const total = added(lines.map((line) => line.lineTotal));

  // paid is the sum of the sale's payments (SALE-2). An overpay's change is given back before the
  // payment is kept (MONEY-4, E3), so paid never passes the total.
  const kept = fit(paid, MONEY_PLACES);
  if (kept.lt("0"))
    throw new RangeError(`Paid can't be below zero, not ${kept.toString()}.`);
  if (kept.gt(total))
    throw new RangeError(
      `Paid ${kept.toString()} is more than the total ${total.toString()}.`,
    );
  return {
    listTotal,
    discountTotal,
    total,
    paid: kept,
    credit: fit(total.minus(kept), MONEY_PLACES),
  };
}
