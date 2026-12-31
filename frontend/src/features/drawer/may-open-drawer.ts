// may-open-drawer.ts — who may open the counter's cash drawer, and its page's address (CASH-1). The PIN's welcome, which
// offers *Droo*, the page itself, which someone may reach by typing its address, and the sale screen, which waits for
// the drawer, all ask here, so they never disagree.
//
// A file of its own, with no API client, as may-sell.ts: a counter screen must never bring the client with it (rule 5,
// ADR-0019).
import type { components } from "@/api/schema";
import { holdsOnSide } from "@/features/people/side-of-row";

type StaffRecord = components["schemas"]["StaffRecord"];

/** The drawer page's address. */
export const DRAWER_PAGE = "/drawer/";

/**
 * Whether this person may open the drawer at a laptop of `sideId`, its home side: whoever may count a drawer there may
 * open it, as the opening is a count too. The server asks the same key of the same side for every opening a laptop
 * pushes, and flags one made without it.
 *
 * Read from the laptop's copy of their row, so it works offline, and a sync that takes the key away hides *Droo* at once.
 */
export function mayOpenDrawer(row: StaffRecord, sideId: string): boolean {
  return holdsOnSide(row, "drawer.count", sideId);
}
