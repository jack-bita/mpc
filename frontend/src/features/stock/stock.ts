// stock.ts — the shop's stock as the office reads it (STK-10): who may open Mzigo, its address, its place in the store of
// server answers, and its three reads: one side's shelf, one product whole, and what expires soon (STK-11).
//
// GET /api/v1/inventory/stock/?side=…&q=…&order=az&size=20&page=1 answers the products of one side, a page of them by its
// number, as "1–20 kati ya 45" needs the count, each with what is left of it in its base unit, the vipimo it is sold in,
// which stockText (src/lib/stock-words.ts) writes "chupa 41" from, how many lots it has and when the first one ends; and
// the shop's today, by which the page says that a date has gone by. The server adds up and searches; the page adds
// nothing up (ADR-0024). It keeps to the sides the person works on.
//
// GET /api/v1/inventory/stock/{id}/ answers one product: what each side the person sees holds of it, its lots with their
// dates, and the total of those sides.
//
// GET /api/v1/inventory/stock/expiring/ answers the lots near their date or past it, on every side the person sees, the
// nearest on top, each with the days it has left; the 100 nearest at most, and how many there are in all.
//
// Not src/offline/stock.ts, which reads the laptop's own copy for the counter (rule 5).
import { useQuery } from "@tanstack/react-query";

import { ASK_AGAIN_EVERY } from "@/api/ask-again";
import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components, operations } from "@/api/schema";
import { whenLaptopsSent } from "@/features/devices/last-sent";
import type { WhoIsHere } from "@/features/people/who-is-here";

export type StockRow = components["schemas"]["StockRow"];
/** A page of one side's list, as the server answers it. */
export type StockPage = components["schemas"]["StockAnswer"];
/** One product whole: each side the person sees, with its lots, and their total. */
export type ProductStock = components["schemas"]["ProductStock"];
export type SideStock = components["schemas"]["SideStock"];
/** One lot near its date or past it, on one side's shelf. */
export type ExpiringLot = components["schemas"]["ExpiringLot"];

/** Mzigo's own address, and the office home's button's. */
export const STOCK_PAGE = "/stock/";

/** The address's name for the product a page of Mzigo shows: /stock/view/?id=…. */
export const STOCK_PRODUCT_PARAM = "id";

/** One product's own page on Mzigo. A query string, as the app has no [id] pages (stock/view/page.tsx). */
export function productStockPage(id: string): string {
  return `${STOCK_PAGE}view/?${new URLSearchParams({ [STOCK_PRODUCT_PARAM]: id }).toString()}`;
}

/** What expires soon, opened from Mzigo (STK-11). */
export const EXPIRING_PAGE = `${STOCK_PAGE}expiring/`;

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
 * the page knows which side (`null`). While a new search goes, or another page, the last answer stays on show, so the
 * lines don't vanish at each pause in the typing; but only the same side's: Dawa's numbers under Vyakula's tab would be
 * read as Vyakula's. Each answer keeps the side, the search and the order it answers (`side`, `asked`, `order`), as
 * Bidhaa's keep theirs; its page and size the server says. And `laptops`, when each last sent, or `null` when the server
 * can't say. */
export function useStock(
  side: string | null,
  { asked, order, size, page }: { asked: string; page: number } & Arrangement,
) {
  return useQuery({
    queryKey: [...STOCK, "list", side, { asked, order, size, page }],
    queryFn: async ({ client }) => {
      // The times first, and only then the numbers (last-sent.tsx). Times read in the last half minute will do: a search
      // asks for new numbers at each pause in the typing, and must not wait for the times too. Read anew for one, they
      // may still do at the page's own minute, soon after, and wait for the next: older than the numbers, never newer.
      const laptops = await whenLaptopsSent(client, ASK_AGAIN_EVERY / 2);
      const stock = await answerOf(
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
      );
      // Never null here, as above.
      return { ...stock, side: side ?? "", asked, order, laptops };
    },
    placeholderData: (last, query) =>
      query?.queryKey[STOCK.length + 1] === side ? last : undefined,
    enabled: side !== null,
  });
}

/** One product's stock. `on`: the person works on a side; nothing is asked for anyone else, nor without an id. */
export function useProductStock(id: string | null, on: boolean) {
  return useQuery({
    queryKey: [...STOCK, "one", id],
    queryFn: () =>
      answerOf(
        api.GET("/api/v1/inventory/stock/{id}/", {
          // Never null here: the query runs only once `enabled`.
          params: { path: { id: id ?? "" } },
        }),
      ),
    enabled: id !== null && on,
  });
}

/** What expires soon, on every side the person sees. `on`: they work on one; nothing is asked for anyone else. Under the
 * stock's own key, so the page's minute asks for it again with the rest. */
export function useExpiring(on: boolean) {
  return useQuery({
    queryKey: [...STOCK, "expiring"],
    queryFn: () => answerOf(api.GET("/api/v1/inventory/stock/expiring/")),
    enabled: on,
  });
}
