// often.ts — how many of this laptop's sales each product was in, over the last 30 days (SALE-16, 03 §5.14). The
// sale's search hands it to findProducts (search.ts), which puts what is asked for most first, for the same words:
//
//   typed "pu" · Pumba, in 40 sales this month   → first
//              · Punje, in 2                     → under it
//
// In how many sales, never how much was sold: a bag and two kilos of pumba for one customer is 1. It is how often a
// seller looks for a product that matters here, and 200 kg in one sale is one look.
//
// Counted from the sales as they lie in the laptop's own `documents`, never kept as a number of its own: a saved count
// would be one more thing to keep true inside every sale's save, which must stay quick (03 §14). Each laptop counts its
// own, so the Dawa counter's best sellers never push Vyakula's about; a wiped laptop starts again from none, and only
// the order suffers. It reads the laptop's database alone (rule 5, ADR-0019).
import Dexie from "dexie";
import { useLiveQuery } from "dexie-react-hooks";

import type { ShopDatabase } from "./db";
import { SALE } from "./receipts";
import type { SoldOften } from "./search";
import { useShopDatabase } from "./this-shop";

/** How far back a sale counts, a default: long enough for a steady order, short enough that what was asked for in the
 * planting season gives way once it is over. */
const DAYS = 30;
const DAY_MS = 24 * 60 * 60 * 1000;

/** The products on a sale, each once. Read with care, though the Uza screen wrote it: a sale out of a rescue file is
 * this laptop's own when it saved the file itself (rescue.ts), and a file can be edited by hand. A damaged one counts
 * for nothing, rather than stopping every search. */
function productsOn(payload: unknown): Set<string> {
  const lines = (payload as { lines?: unknown } | null)?.lines;
  if (!Array.isArray(lines)) return new Set();
  return new Set(
    lines
      .map((line) => (line as { product?: unknown } | null)?.product)
      .filter((product) => typeof product === "string"),
  );
}

/**
 * How many of this laptop's sales of the last 30 days each product was in, by product id; a product it doesn't name was
 * in none. `now` is this laptop's clock, in ms, as each sale's own time is.
 *
 * A sale the server refused counts too: the customer did ask for the goods. One a rescue file carried here from another
 * laptop doesn't: it was sold at that laptop's counter, perhaps on another side.
 */
export async function readSoldOften(
  db: ShopDatabase,
  now: number,
): Promise<SoldOften> {
  const from = new Date(now - DAYS * DAY_MS).toISOString();
  // By kind and time together (db.ts, version 1), so a year of older sales is never read. No upper end: a sale made
  // while the clock ran ahead is still a sale made here. The times compare as text, each in UTC as the save writes it.
  const sales = await db.documents
    .where("[type+client_time]")
    .between([SALE, from], [SALE, Dexie.maxKey])
    .toArray();

  const often = new Map<string, number>();
  for (const sale of sales) {
    if (sale.carried_from !== undefined) continue;
    for (const product of productsOn(sale.payload))
      often.set(product, (often.get(product) ?? 0) + 1);
  }
  return often;
}

/** What this laptop sells often, read live: a sale just made counts at the next search. Undefined while its first read
 * runs, or on a laptop with no shop. */
export function useSoldOften(): SoldOften | undefined {
  const db = useShopDatabase();
  return useLiveQuery(
    async () => (db === null ? undefined : readSoldOften(db, Date.now())),
    [db],
  );
}
