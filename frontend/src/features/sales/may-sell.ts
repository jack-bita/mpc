// may-sell.ts — who may open the counter's sale screen, and its address (SALE-3). Both the PIN's welcome, which
// offers *Uza*, and the sale screen itself, which someone may reach by typing its address, ask the same question
// here, so the button and the screen never disagree.
//
// A file of its own, with no API client: the sale screen is a counter screen, which must never bring the client
// with it (rule 5, ADR-0019), and the counter's lint rule reads only the screen's own code (side-of-row.ts).
import type { components } from "@/api/schema";
import { holdsOnSide } from "@/features/people/side-of-row";

type StaffRecord = components["schemas"]["StaffRecord"];

/** The sale screen's address. */
export const SALE_PAGE = "/sale/";

/**
 * The two keys a one-screen sale needs: writing it, and taking its money. The server asks both of every sale a
 * laptop pushes, and flags one made without either (SALE-15); so the counter offers a sale only to someone who
 * holds both, never a half that the server would flag.
 */
export const SELLING_KEYS = ["sale.write", "sale.take_payment"] as const;

/**
 * Whether this person may sell at a laptop of `sideId`, its home side: a sale takes that side's stock and goes
 * into that side's drawer (SALE-15, `made_on`), so a key held on another side doesn't count. A key on every side
 * does, as the server counts it.
 *
 * Read from the laptop's copy of their row, so it works offline, and a sync that takes a key away hides *Uza*
 * at once. It only keeps the button from the wrong hands: the server checks every sale it is sent all the same.
 */
export function maySell(row: StaffRecord, sideId: string): boolean {
  return SELLING_KEYS.every((key) => holdsOnSide(row, key, sideId));
}
