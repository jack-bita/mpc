// stock.ts — the shop's stock as the office reads it (STK-10): who may open Mzigo, its address, its place in the store of
// server answers, and the read of one side's shelf.
//
// GET /api/v1/inventory/stock/?side=…&q=… answers the products of one side, A to Z, each with what is left of it in its
// base unit, the vipimo it is sold in, which stockText (src/lib/stock-words.ts) writes "chupa 41" from, how many lots it
// has and when the first one ends; and the shop's today, by which the page says that a date has gone by. The server
// adds up and searches; the page adds nothing up (ADR-0024). It keeps to the sides the person works on.
//
// Not src/offline/stock.ts, which reads the laptop's own copy for the counter (rule 5).
import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components } from "@/api/schema";
import type { WhoIsHere } from "@/features/people/who-is-here";

export type StockRow = components["schemas"]["StockRow"];

/** Mzigo's own address, and the office home's button's. */
export const STOCK_PAGE = "/stock/";

/** The stock's place in the store of server answers. */
export const STOCK = ["inventory", "stock"] as const;

/** The address's names for the open side and the search: /stock/?side=…&q=kupe. */
export const SIDE_PARAM = "side";
export const SEARCH_PARAM = "q";

/** The longest search the server takes, as on Bidhaa (StockQuery, 400 max_length past it). */
export const SEARCH_MOST = 100;

/** Whether the person may open Mzigo: they work on a side. No key of its own: whoever works on a side sees what is left
 * there, a seller too, as Uza tells her the same (Jack, STK-10: A). */
export function mayOpenStock(me: WhoIsHere): boolean {
  return me.permissions.sides.length > 0;
}

/** What is left on one side of the products a search finds, of all of them for ""; nothing is asked until the page knows
 * which side (`null`). While a new search goes, the last answer stays on show, so the lines don't vanish at each pause in
 * the typing; but only the same side's: Dawa's numbers under Vyakula's tab would be read as Vyakula's. Each answer keeps
 * the search it answers (`asked`), as Bidhaa's do. */
export function useStock(side: string | null, asked: string) {
  return useQuery({
    queryKey: [...STOCK, "list", side, asked],
    queryFn: async () => ({
      ...(await answerOf(
        api.GET("/api/v1/inventory/stock/", {
          params: {
            // Never null here: the query runs only once `enabled`.
            query: { side: side ?? "", ...(asked === "" ? {} : { q: asked }) },
          },
        }),
      )),
      asked,
    }),
    placeholderData: (last, query) =>
      query?.queryKey[STOCK.length + 1] === side ? last : undefined,
    enabled: side !== null,
  });
}
