// typed-size.ts — a size as a person types it into a box (CAT-4): how many of a product's base unit one selling unit
// holds, "50" kg in a bag, "0.5" of a litre in a small bottle, "0.25" kg in a quarter. One reading, so CAT-9's change of
// a kipimo takes the same shapes. And a reorder level, "5" kg left on a side's shelf, where 0 is "when it runs out"
// (CAT-11).
import { Decimal, QUANTITY_PLACES } from "./decimal";

/** Digits, then a point and up to three more, as a quantity is kept (numeric(14,3)): 11 digits before the point at most,
 * the column's own limit. A comma is refused, never read as a point: "1,000" would be a thousand to one person and one
 * to another. */
const SIZE = new RegExp(`^\\d{1,11}(\\.\\d{1,${QUANTITY_PLACES}})?$`);

/** The size as the server takes it, "50" or "0.5", or null for anything else, and for nothing: "0" holds no kg at all
 * (selling_unit.factor_invalid). Read with big.js, never as a plain number (rule 3). */
export function typedSize(typed: string): string | null {
  const trimmed = typed.trim();
  if (!SIZE.test(trimmed)) return null;
  return new Decimal(trimmed).gt("0") ? trimmed : null;
}

/** A reorder level as the server takes it (CAT-11): the same shapes as a size, 0 allowed ("when it runs out"), or null
 * for anything else. An empty box is none, which the Sheet sends as null before it asks this. */
export function typedLevel(typed: string): string | null {
  const trimmed = typed.trim();
  return SIZE.test(trimmed) ? trimmed : null;
}
