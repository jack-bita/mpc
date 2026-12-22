// cash.ts — the cash a customer hands over, against the sale's *Jumla*, on the Uza screen (SALE-3): the change to give
// back, or what is still owed. Pure: no database, no screen, so each case is a plain test.
//
//   Jumla 67,800, given 70,000   → Chenji 2,200
//   Jumla 67,800, given 66,600   → Bado 1,200
//   Jumla 67,800, given 62,012,345   → too much: a code scanned into the box, never a sale
//
// Only the screen's: the sale's payment is its total (SALE-1, SALE-4), never what was handed over. Wrong change is
// one of the shop's daily losses (spec §4), so the screen does the sum, never the seller's head.
import type { Big } from "big.js";

import { Decimal } from "@/lib/decimal";

/** The longest amount the box takes: twelve digits of shillings, which a money column holds with its two places. */
export const CASH_DIGITS = 12;

/** Change this big is no customer's: the largest note is 10,000, so nobody hands over 100,000 more than they owe. It is
 * a zero too many, or a product scanned while the keyboard is in this box: a scanner types its code here and presses
 * Enter, which would keep the sale without that product, with millions of change (SALE-4's review). As big.js, whose
 * strict mode refuses a plain number. */
export const CHANGE_TOO_BIG = new Decimal("100000");

/** What the cash given comes to, against the total. */
export type CashBack =
  | { kind: "change"; amount: Big }
  | { kind: "short"; amount: Big }
  | { kind: "tooMuch" }
  | { kind: "invalid" };

/**
 * The change, or what is still owed, for the cash `typed`, against `total`; undefined while nothing is typed. Whole
 * shillings only, as notes and coins are, and as a phone's number pad types them; a comma between thousands is read,
 * as people write 70,000. Anything else (a point, a minus, letters, a comma out of place) is invalid, never guessed.
 */
export function cashBack(typed: string, total: Big): CashBack | undefined {
  const plain = typed.trim();
  if (plain === "") return undefined;
  // 70000 or 70,000: digits, or groups of three after the first one to three.
  if (!/^(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)$/.test(plain))
    return { kind: "invalid" };
  const digits = plain.replaceAll(",", "");
  if (digits.length > CASH_DIGITS) return { kind: "invalid" };
  const given = new Decimal(digits);
  if (given.lt(total)) return { kind: "short", amount: total.minus(given) };
  const change = given.minus(total);
  return change.gte(CHANGE_TOO_BIG)
    ? { kind: "tooMuch" }
    : { kind: "change", amount: change };
}
