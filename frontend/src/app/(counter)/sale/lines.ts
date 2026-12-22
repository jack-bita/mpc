// lines.ts — a sale's lines on the Uza screen, and their sums (SALE-3): adding a kipimo, the quantity a seller types,
// and each line's total and the sale's *Jumla*. Pure: no database, no clock, so each rule is a plain test. The sums
// themselves are SALE-1's (lib/sale.ts), the same the server works out again (SALE-15's `total_mismatch`).
//
//   Asha adds Pumba's bag      Pumba · Mfuko 50 kg   1 × 65,000   65,000
//   and its kilo, types 2      Pumba · Kilo          2 ×  1,400    2,800
//                                                      Jumla      67,800
//
// The lines live in the screen's memory only: nothing is saved before *Thibitisha* (confirm.ts).
import type { Big } from "big.js";

import { Decimal } from "@/lib/decimal";
import { newId } from "@/lib/ids";
import { lineSums, type LineSums, saleTotals } from "@/lib/sale";
import type { PriceRow, ProductRow, SellingUnitRow } from "@/offline/db";

/** One line of the sale, as the seller sees it. */
export interface SaleLine {
  /** The line's own id, made here: SALE-4 sends it, and the server keeps it (03 §6.2, SALE-2's review). */
  id: string;
  product: ProductRow;
  unit: SellingUnitRow;
  /** The price row the line was added at, kept with it: the price the customer heard. A price a pull brings later,
   * or one that starts at the shop's midnight, is the next line's (the card's default). */
  price: PriceRow;
  /** What the seller typed, as typed: checked by `wholeQuantity`, so a box half-typed never becomes a number. */
  quantity: string;
}

/** The most a line takes: five digits, which no shop's counter passes, and every column holds (SALE-2). As big.js,
 * whose strict mode refuses a plain number, so no float ever meets a quantity (rule 3). */
export const QUANTITY_MOST = new Decimal("99999");

/** A typed quantity as a number, or undefined when it isn't one this version takes: a whole number from 1 to 99,999.
 * Half a kilo is SALE-7's, with weighed units. Only digits: "1e3", " 2", "2.0" and "-1" are refused, never guessed. */
export function wholeQuantity(typed: string): Big | undefined {
  if (!/^[0-9]{1,5}$/.test(typed)) return undefined;
  const quantity = new Decimal(typed);
  return quantity.gte("1") && quantity.lte(QUANTITY_MOST)
    ? quantity
    : undefined;
}

/**
 * The lines with one more of `unit`: the same kipimo at the same price again adds 1 to its line, so a bag scanned
 * twice is 2; any other is a new line of 1, at the end. A line whose quantity isn't a number yet gets 1 more of
 * nothing: it becomes 1. Gives the lines, and the id of the line that changed, for the screen to move to.
 */
export function addOne(
  lines: readonly SaleLine[],
  product: ProductRow,
  unit: SellingUnitRow,
  price: PriceRow,
): { lines: SaleLine[]; changed: string } {
  // Same kipimo and same price row: one line. A new price for the kipimo since (a pull mid-sale) makes a new line,
  // at the new price, so no line ever holds two prices.
  const same = lines.find(
    (line) => line.unit.id === unit.id && line.price.id === price.id,
  );
  if (same === undefined) {
    const line: SaleLine = { id: newId(), product, unit, price, quantity: "1" };
    return { lines: [...lines, line], changed: line.id };
  }
  const now = wholeQuantity(same.quantity);
  const next = now === undefined ? new Decimal("1") : now.plus("1");
  return {
    lines: lines.map((line) =>
      line === same
        ? {
            ...line,
            quantity: next.gt(QUANTITY_MOST) ? line.quantity : next.toString(),
          }
        : line,
    ),
    changed: same.id,
  };
}

/** A money step as the shop's rounding takes it: above zero, with at most two places (roundMoney and fit refuse any
 * other, and would stop the screen mid-sale). */
const STEP = /^[0-9]+(\.[0-9]{1,2})?$/;

/**
 * The shop's rounding step from its stored text, or undefined for a damaged one: "abc", "0", "0.001". The server
 * never stores such a step; a damaged copy on the laptop must still never stop the Uza screen, so the sums are left
 * blank instead, as a damaged `stock.block_negative` reads as off.
 */
export function stepOf(stored: string | null | undefined): Big | undefined {
  if (stored === null || stored === undefined || !STEP.test(stored))
    return undefined;
  const step = new Decimal(stored);
  return step.gt("0") ? step : undefined;
}

/** A sale's sums: each line's, undefined for one whose quantity isn't a number yet; and the *Jumla*, undefined until
 * every line has a number, as a total that leaves a line out would be wrong. */
export interface Worked {
  lines: Map<string, LineSums | undefined>;
  total: Big | undefined;
}

/**
 * Each line's total and the sale's, with the shop's rounding step (`money.rounding_step`, read from the laptop): at
 * the list price, as no price is bargained before SALE-5. Each line rounded on its own, then added (03 §8), by SALE-1's
 * own sums, never a sum of this screen's.
 */
export function workOut(lines: readonly SaleLine[], step: Big): Worked {
  const sums = new Map<string, LineSums | undefined>();
  for (const line of lines) {
    const quantity = wholeQuantity(line.quantity);
    const list = new Decimal(line.price.retail);
    sums.set(
      line.id,
      quantity === undefined ? undefined : lineSums(quantity, list, list, step),
    );
  }
  const every = [...sums.values()];
  const complete = every.filter((sum): sum is LineSums => sum !== undefined);
  // Paid 0: the cash given is the screen's alone, never the sale's (the card's *The cash*).
  const total =
    complete.length === every.length
      ? saleTotals(complete, new Decimal("0")).total
      : undefined;
  return { lines: sums, total };
}
