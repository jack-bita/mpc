// stock-warning.ts — when a sale takes more of a product than this side's shelf holds, by the laptop's count (SALE-3,
// ADR-0010). It owns the sum and the live read of the stock; lines-list.tsx shows the warning.
//
//   Dawa holds 1,335.5 kg of pumba (mifuko 26 + kilo 35.5). Asha types 30 bags: 1,500 kg, more than 1,335.5.
//   Under the line: "Kompyuta hii inaonyesha mzigo wa mifuko 26 + kilo 35.5 tu."
//
// A warning, never a stop: the stock number never blocks a real sale (ADR-0010, D10), as counts start imperfect and
// a shop that can't ring up the bag in the customer's hands stops using the system. Where the side's
// `stock.block_negative` is on, the warning says so, and *Thibitisha* won't save it (whyHeld).
import type { Big } from "big.js";
import { useLiveQuery } from "dexie-react-hooks";
import { useMemo } from "react";

import { useThisDevice } from "@/features/devices/this-device";
import { Decimal } from "@/lib/decimal";
import type { SellingUnitRow, ShopDatabase } from "@/offline/db";
import { stockOf } from "@/offline/stock";
import { useShopDatabase } from "@/offline/this-shop";

import { type SaleLine, wholeQuantity } from "./lines";

/** A product as the laptop holds it now: its stock on this side, in its base unit; its vipimo, to write it in; and
 * whether it tracks lots, which the office may switch on after the line was added, until its first goods come. */
export interface LineStock {
  stock: Big;
  units: SellingUnitRow[];
  tracksBatches: boolean;
}

/** The sale's products as the laptop holds them now, by id: null for one gone from the laptop, archived by a pull while
 * its line was on the sale. A product not in the map isn't read yet: useLiveQuery gives the last sale's map for a moment
 * after a new product is added, so a missing one says nothing of its stock. */
export type LineStocks = ReadonlyMap<string, LineStock | null>;

/**
 * The products whose lines take more than this side's stock: their lines' base quantities (quantity × the kipimo's
 * size: 30 bags of 50 kg is 1,500 kg) added up, against the stock. A line whose quantity isn't a number yet counts as
 * none. A product whose stock isn't read yet, or gone from the laptop, is left out: no warning without a count.
 */
export function overStock(
  lines: readonly SaleLine[],
  stocks: LineStocks,
): Set<string> {
  const taken = new Map<string, Big>();
  for (const line of lines) {
    const quantity = wholeQuantity(line.quantity);
    if (quantity === undefined) continue;
    const base = quantity.times(new Decimal(line.unit.factor));
    taken.set(
      line.product.id,
      (taken.get(line.product.id) ?? new Decimal("0")).plus(base),
    );
  }
  const over = new Set<string>();
  for (const [product, amount] of taken) {
    const held = stocks.get(product);
    if (held && amount.gt(held.stock)) over.add(product);
  }
  return over;
}

/** Each product's stock on `side` and its vipimo, for the products named; null for one gone from the laptop, as stockOf
 * answers nothing for it. */
export async function readLineStocks(
  db: ShopDatabase,
  products: readonly string[],
  side: string,
): Promise<LineStocks> {
  const stocks = new Map<string, LineStock | null>();
  for (const product of products) {
    const stock = await stockOf(db, product, side);
    if (stock === undefined) {
      stocks.set(product, null);
      continue;
    }
    const units = await db.selling_unit
      .where("product")
      .equals(product)
      .toArray();
    const row = await db.product.get(product);
    stocks.set(product, {
      stock,
      units,
      tracksBatches: row?.tracks_batches === true,
    });
  }
  return stocks;
}

/** The stock of each product on the sale, on this laptop's side, read live: a pull that brings a new count,
 * or a sale kept here, redraws the warning. Undefined while it is read. */
export function useLineStocks(
  lines: readonly SaleLine[],
): LineStocks | undefined {
  const db = useShopDatabase();
  const side = useThisDevice()?.homeSide.id;
  // The products, each once, as one text: a new quantity typed asks nothing new of the database.
  const products = useMemo(
    () => [...new Set(lines.map((line) => line.product.id))].sort().join(" "),
    [lines],
  );
  return useLiveQuery(
    async () =>
      db === null || side === undefined
        ? undefined
        : db.transaction(
            "r",
            // The pending effects too: stockOf adds what was sold here since (SALE-4).
            [db.product, db.stock_balance, db.pending_effects, db.selling_unit],
            () =>
              readLineStocks(
                db,
                products === "" ? [] : products.split(" "),
                side,
              ),
          ),
    [db, side, products],
  );
}
