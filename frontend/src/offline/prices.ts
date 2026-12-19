// prices.ts — which price of a kipimo is in force on a day, worked out on the laptop from the rows it
// pulled (CAT-6, 02 §6). A pure calculation: no database, no clock, so each case is a plain test.
//
// The same answer the server's price_on gives (apps/catalog/selectors.py), so an offline laptop sells at
// the price the office would say that day. Meneja sets the kilo at 1,450 from tomorrow; the laptop gets
// the row today, and this picks it from the shop's midnight on, with no sync in between. The day is the
// shop's own (shopToday, rules.ts), never the laptop's.
import type { components } from "@/api/schema";

type PriceRow = components["schemas"]["PriceRecord"];

/**
 * A kipimo's price on `day` ("2026-12-19"): its row that started last, on or before the day. Undefined
 * when none has started: a kipimo with no price is never given a guessed one, as on the server.
 *
 * A same-day fix is settled before this runs: the laptop holds one row per kipimo and day, the last one
 * it was given (pull.ts, applyPrice), the one the server reads. A row that is over (a newer one started)
 * stays on the laptop until its next refill, which comes only with a release that adds a list, so for
 * months, and is passed by here. So a screen reads a price through this, never a kipimo's rows as they
 * are (CAT-6's review).
 *
 * Days compare as text: ISO dates sort as they read.
 */
export function priceOn(
  rows: readonly PriceRow[],
  sellingUnit: string,
  day: string,
): PriceRow | undefined {
  let best: PriceRow | undefined;
  for (const row of rows) {
    if (row.selling_unit !== sellingUnit || row.effective_from > day) continue;
    if (best === undefined || row.effective_from > best.effective_from)
      best = row;
  }
  return best;
}
