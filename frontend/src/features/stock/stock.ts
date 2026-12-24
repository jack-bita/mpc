// stock.ts — the shop's stock as the office reads it (STK-10): who may open Mzigo, its address, its place in the store of
// server answers, and the read of one side's shelf.
//
// GET /api/v1/inventory/stock/?side=…&q=…&order=az&size=20&page=1 answers the products of one side, a page of them by its
// number, as "1–20 kati ya 45" needs the count, each with what is left of it in its
// base unit, the vipimo it is sold in, which stockText (src/lib/stock-words.ts) writes "chupa 41" from, how many lots it
// has and when the first one ends; and the shop's today, by which the page says that a date has gone by. The server
// adds up and searches; the page adds nothing up (ADR-0024). It keeps to the sides the person works on.
//
// Not src/offline/stock.ts, which reads the laptop's own copy for the counter (rule 5).
import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components, operations } from "@/api/schema";
import type { WhoIsHere } from "@/features/people/who-is-here";

export type StockRow = components["schemas"]["StockRow"];
/** A page of one side's list, as the server answers it. */
export type StockPage = components["schemas"]["StockAnswer"];

/** Mzigo's own address, and the office home's button's. */
export const STOCK_PAGE = "/stock/";

/** The stock's place in the store of server answers. */
export const STOCK = ["inventory", "stock"] as const;

/** The address's names for what the list shows: /stock/?side=…&q=kupe&order=za&size=50&page=2. */
export const SIDE_PARAM = "side";
export const SEARCH_PARAM = "q";
export const ORDER_PARAM = "order";
export const SIZE_PARAM = "size";
export const PAGE_PARAM = "page";

type Query = operations["inventory_stock_list"]["parameters"]["query"];
export type NameOrder = NonNullable<Query["order"]>;
export type PageSize = NonNullable<Query["size"]>;

/** Panga's two orders and four sizes (Jack, STK-10), as the server takes them, and what the list opens with. */
export const NAME_ORDERS = ["az", "za"] as const satisfies NameOrder[];
export const PAGE_SIZES = [10, 20, 50, 100] as const satisfies PageSize[];
export const ORDER_AT_FIRST: NameOrder = "az";
export const SIZE_AT_FIRST: PageSize = 20;

/** How the list is arranged: its order, and how many products at a time. */
export interface Arrangement {
  order: NameOrder;
  size: PageSize;
}

/** What the address, or a row of Panga, says, or what the list opens with for anything else: the server refuses an order
 * or a size it doesn't know, and a page that opens on a refusal helps nobody. */
export function orderFrom(word: string | null): NameOrder {
  return NAME_ORDERS.find((each) => each === word) ?? ORDER_AT_FIRST;
}
export function sizeFrom(word: string | null): PageSize {
  return PAGE_SIZES.find((each) => String(each) === word) ?? SIZE_AT_FIRST;
}
/** A page's number, from 1; five digits at most, past any shop's list. */
export function pageFrom(word: string | null): number {
  return word !== null && /^[1-9]\d{0,4}$/.test(word) ? Number(word) : 1;
}

/** The longest search the server takes, as on Bidhaa (StockQuery, 400 max_length past it). */
export const SEARCH_MOST = 100;

/** Whether the person may open Mzigo: they work on a side. No key of its own: whoever works on a side sees what is left
 * there, a seller too, as Uza tells her the same (Jack, STK-10: A). */
export function mayOpenStock(me: WhoIsHere): boolean {
  return me.permissions.sides.length > 0;
}

/** What is left on one side of the products a search finds, of all of them for "", a page of them; nothing is asked until
 * the page knows which side (`null`). While a new search goes, or another page, the last answer stays on show, so the lines don't vanish at each pause in
 * the typing; but only the same side's: Dawa's numbers under Vyakula's tab would be read as Vyakula's. Each answer keeps
 * the search and the order it answers (`asked`, `order`), as Bidhaa's keep theirs; its page and size the server says. */
export function useStock(
  side: string | null,
  { asked, order, size, page }: { asked: string; page: number } & Arrangement,
) {
  return useQuery({
    queryKey: [...STOCK, "list", side, { asked, order, size, page }],
    queryFn: async () => ({
      ...(await answerOf(
        api.GET("/api/v1/inventory/stock/", {
          params: {
            // Never null here: the query runs only once `enabled`.
            query: {
              side: side ?? "",
              ...(asked === "" ? {} : { q: asked }),
              order,
              size,
              page,
            },
          },
        }),
      )),
      asked,
      order,
    }),
    placeholderData: (last, query) =>
      query?.queryKey[STOCK.length + 1] === side ? last : undefined,
    enabled: side !== null,
  });
}
