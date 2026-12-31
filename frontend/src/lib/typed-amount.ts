// typed-amount.ts — an amount of money as a person types it into a box (WAGE-1): a worker's daily rate, the day's meal
// money (WAGE-7), an advance (WAGE-8), and the cash counted in a drawer (CASH-1). One reading, so every box takes the
// same shapes.
import { Decimal } from "./decimal";

/** Whole shillings, as Baba types them, "10,000", "10 000" or "10000". The same shapes as a money rule's box
 * (setting-form.tsx): a point and cents are refused, as the shop's money has none (Jack, 16 Nov 2026). */
const WHOLE = /^(\d+|[1-9]\d{0,2}([, ]\d{3})+)$/;

/** The longest amount of cash a box takes: twelve digits of shillings, which a money column holds with its two places. */
export const CASH_DIGITS = 12;
/** The same with a comma between each three digits, 999,999,999,999: the box's own limit of letters. */
export const CASH_LETTERS = CASH_DIGITS + 3;

/** The digits of a whole amount, or null for anything else. */
function wholeDigits(typed: string): string | null {
  const trimmed = typed.trim();
  return WHOLE.test(trimmed) ? trimmed.replace(/[, ]/g, "") : null;
}

/** An amount above 0: its digits, as the server takes them, or null for anything else. */
export function typedAmount(typed: string): string | null {
  const digits = wholeDigits(typed);
  if (digits === null) return null;
  // Above nothing, as the server asks: "0" and "000" are no amount. "0" as text: the shared Decimal is strict, and refuses
  // a plain number, so no float ever reaches money (rule 3).
  return new Decimal(digits).gt("0") ? digits : null;
}

/** Cash counted: its digits, "20000", or null for anything else. 0 is an amount here, a drawer counted and found empty
 * (CASH-1); an empty box isn't, as nobody counted. With no zeros in front, as the screen that saves it shows it too.
 * However long: a box says itself how much is too much, as a code scanned into it isn't badly typed but far too big. */
export function typedCash(typed: string): string | null {
  const digits = wholeDigits(typed);
  return digits === null ? null : new Decimal(digits).toFixed(0);
}
