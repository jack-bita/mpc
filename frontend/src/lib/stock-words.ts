// stock-words.ts — a product's stock in the shop's own words: "mifuko 26 + kilo 35.5", "chupa 20". It owns stockText,
// the one way a screen writes a stock: the counter's *Uza* (SALE-3), from the laptop's own copy, and the office's
// *Mzigo* (STK-10), from the server's answer. So both say the same thing of the same shelf.
//
// formatStock (format.ts) does the counting and the writing; this gathers what it needs: the product's vipimo, biggest
// first, and the word for what is left over, in the base unit. That word is the shop's own where the shop sells the base
// unit whole: the kideri vaccine is counted in pieces and sold by the bottle, so its shelf holds "chupa 20", and nobody
// there says "vipande 20" (Jack, STK-10).
import type { Big } from "big.js";

import { Decimal } from "./decimal";
import { formatStock, type UnitName, type UnitWords } from "./format";
import type { UnitCode } from "./units";

/** A kipimo as far as counting stock goes. The laptop's row of it and the office's answer both hold these. */
export interface CountedUnit {
  factor: string;
  word_one: string;
  word_many: string;
  is_weighed: boolean;
  is_default: boolean;
}

/** The root word book's translator, as use-intl gives it with no section: only the keys this reads, `stock.part` and
 * the base units' words, so a key renamed in the books fails the type check here. */
type Words = ((
  key: "stock.part",
  values: { count: string; unit: string },
) => string) &
  ((key: `stock.base.${UnitCode}.${"one" | "many"}`) => string);

/**
 * `stock`, in the product's base unit, as people count it, with the vipimo it is sold in now. The product names its
 * base unit as text, as both the laptop's row and the server's answer do.
 */
export function stockText(
  stock: Big,
  product: { base_unit: string },
  units: readonly CountedUnit[],
  words: Words,
): string {
  const { counted, rest } = waysToCount(
    stock,
    product.base_unit as UnitCode,
    units,
    words,
  );
  return formatStock(stock, counted, rest, (part) => words("stock.part", part));
}

/**
 * The vipimo formatStock counts in, biggest first, and the two words for what is left over, in the base unit. What
 * decides is the kipimo of size 1, the base unit sold as it is:
 *
 * - Counted whole, a bottle of one litre: it lends its word to the rest, "chupa 20", as nothing smaller is sold. With a
 *   smaller bottle beside it, it is counted in its own place, "chupa 10 + chupa ndogo 1", and the rest is litres.
 * - Sold by weight, Pumba's kilo: it is the rest itself, in any amount, "kilo 35.5". So nothing smaller is counted, as a
 *   packet of a quarter kilo beside the scale would make it "pakiti 142".
 * - None: every size is counted, and the rest is in the base unit.
 */
function waysToCount(
  stock: Big,
  code: UnitCode,
  units: readonly CountedUnit[],
  words: Words,
): { counted: UnitName[]; rest: UnitWords } {
  const sizes = biggestFirst(units);
  const bigger = sizes.filter((unit) => unit.factor.gt("1"));
  const smaller = sizes.filter((unit) => unit.factor.lt("1"));
  const ones = units.filter((unit) => new Decimal(unit.factor).eq("1"));
  const [whole] = biggestFirst(ones.filter((unit) => !unit.is_weighed));
  // The base unit's own words are the open book's, "kipande" for one and "vipande" for many in Swahili (CAT-2's note), as
  // the four units are code, and their words the books', not the shop's (ADR-0040): "35.5 kg" in English.
  const book = {
    one: words(`stock.base.${code}.one`),
    many: words(`stock.base.${code}.many`),
  };
  if (whole === undefined)
    return { counted: ones.length > 0 ? bigger : sizes, rest: book };
  // With nothing left there is nothing to count, and the shop still says it of its bottles: "chupa 0".
  if (smaller.length === 0 || stock.eq("0"))
    return { counted: bigger, rest: whole };
  return { counted: [...bigger, whole, ...smaller], rest: book };
}

/**
 * The vipimo by size, biggest first, each size once. The books let a product have two vipimo of 50 kg, a mfuko and a
 * gunia, as only their names must differ, and splitIntoUnits refuses a size twice: a throw while drawing takes the whole
 * page away, for one product's words. The counter's first pick lends its word, as stock can't say which of the two a
 * customer will ask for; when neither is, the first in the order given.
 */
function biggestFirst(units: readonly CountedUnit[]): UnitName[] {
  return (
    units
      .map((unit) => ({
        factor: new Decimal(unit.factor),
        one: unit.word_one,
        many: unit.word_many,
        first_pick: unit.is_default,
      }))
      .sort(
        (a, b) =>
          b.factor.cmp(a.factor) || Number(b.first_pick) - Number(a.first_pick),
      )
      // Sorted, two of one size stand together, the first pick before the other: keep the first of each size.
      .filter((unit, at, all) => !all[at - 1]?.factor.eq(unit.factor))
  );
}
