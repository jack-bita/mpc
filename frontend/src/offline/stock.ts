// stock.ts — a product's stock on one side, read on the laptop from the totals it pulled, and the words
// it is written in (STK-2, 02 §7). It owns stockOf, stockUnits and baseWords; formatStock (src/lib/format.ts)
// does the writing.
//
// The server keeps one total per shelf, product and lot (StockBalance, STK-1), and every laptop of the shop
// holds a copy, each total with its side (the stock_balance drawer, db.ts). The Dawa laptop asks "how much
// pumba is on Dawa's shelf?": stockOf adds up Dawa's totals of pumba, every lot of a drug included, and
// SALE-3's screen writes it "mifuko 26 + kilo 35.5". Offline too: it reads Dexie only (rule 5). On top come
// the sales made here that those totals don't include yet, their pending effects (SALE-4), so a bag sold is off the
// shelf at once, before the server hears of it:
//
//   the server's last count   26 bags     a sale waiting here   −1 bag     on the screen   25 bags
//
// The totals and the effects change together, in the pull's one transaction (sync/pull.ts), so a sale is counted once.
// One gap is left as it is (SALE-4's card): when the server kept a sale but its answer was lost on the way back, the
// pull may bring the new total before the next push learns that, and the sale is counted twice, for up to 5 minutes
// (the push's longest wait, sync/backoff.ts). The count is then only too low, puts itself right, and *Tuma sasa* ends
// it at once.
import type { Big } from "big.js";

import type { components } from "@/api/schema";
import { Decimal } from "@/lib/decimal";
import type { UnitName, UnitWords } from "@/lib/format";
import type { UnitCode } from "@/lib/units";

import type { ShopDatabase } from "./db";

type SellingUnitRow = components["schemas"]["SellingUnitRecord"];

/**
 * How much of `product` is on `side`'s shelf, in its base unit (S2): the side's totals added up, every lot
 * of a drug included, and what was sold here since (the pending effects). 0 for a product on sale that has no
 * total yet (never delivered). Undefined for a product this laptop doesn't hold, an archived one: its totals stay
 * on the laptop (STK-2), but the counter doesn't sell it, so it has no stock to show. Below 0 too (D10), as the
 * server's total can be.
 *
 * Called inside a transaction, that one must name `pending_effects` beside `product` and `stock_balance`, or Dexie
 * throws. And it should be one: read apart, a pull landing between the two reads would show a sale twice, or not at all.
 */
export async function stockOf(
  db: ShopDatabase,
  product: string,
  side: string,
): Promise<Big | undefined> {
  if ((await db.product.get(product)) === undefined) return undefined;
  const totals = await db.stock_balance
    .where("[product+side]")
    .equals([product, side])
    .toArray();
  const soldSince = await db.pending_effects
    .where("[product+side]")
    .equals([product, side])
    .toArray();
  // big.js, never a plain number: 0.1 + 0.2 must be 0.3 (rule 3). An effect of goods sold is below 0, so adding it
  // takes them off.
  return [...totals, ...soldSince].reduce(
    (sum, row) => sum.plus(row.quantity),
    new Decimal("0"),
  );
}

/**
 * A product's vipimo as formatStock writes stock in them: biggest first, each with its two words. A kipimo
 * of factor 1 is the base unit itself sold as it is (Pumba's kilo): left to the base unit's words, or 35.5 kg
 * would read "kilo 35 + kilo 0.5". The caller passes the product's vipimo the laptop holds (only those in
 * use are sent, CAT-6).
 */
export function stockUnits(units: readonly SellingUnitRow[]): UnitName[] {
  return units
    .map((unit) => ({
      factor: new Decimal(unit.factor),
      one: unit.word_one,
      many: unit.word_many,
    }))
    .filter((unit) => !unit.factor.eq("1"))
    .sort((a, b) => b.factor.cmp(a.factor));
}

/**
 * A base unit's two words, by its code ("kg", "L", "pcs", "m"), from the open book: "kipande" for one and
 * "vipande" for many in Swahili (CAT-2's note). The four units are code, so their words are the books', not
 * the shop's (ADR-0040). `t` is the screen's translator. A product's row names its unit as text: the
 * screen passes it `as UnitCode`, as the product screens do.
 */
export function baseWords(
  code: UnitCode,
  t: (key: `stock.base.${UnitCode}.${"one" | "many"}`) => string,
): UnitWords {
  return {
    one: t(`stock.base.${code}.one`),
    many: t(`stock.base.${code}.many`),
  };
}
