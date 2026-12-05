// products.ts — the shop's products as the office reads them (CAT-3, 03 §5.10): who may open Bidhaa, the list's place in
// the store of server answers, and the list read a page at a time, with the server's search.
//
// GET /api/v1/catalog/products/?q=… answers the active products the person sees, A to Z, 50 at a time: those sold on a
// side they work on, each with its sides, its default unit and today's price; and whether the search only came close
// (`close`). The server searches: a product's name, other names and tags, case and accents ignored (03 §5.14).
"use client";

import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components } from "@/api/schema";
import type { WhoIsHere } from "@/features/people/who-is-here";

export type ProductLine = components["schemas"]["ProductLine"];
/** A page of the server's answer, and the search it answers. */
type ProductsPage = components["schemas"]["PaginatedProductLineList"] & {
  asked: string;
};

/** Bidhaa, the list. */
export const PRODUCTS_PAGE = "/products/";

/** The products' place in the store of server answers. */
export const PRODUCTS = ["catalog", "products"] as const;

/** The address's name for what was typed in the search box: /products/?q=kupe. */
export const SEARCH_PARAM = "q";

/** The longest search the server takes, as long as a product's name (ProductsQuery, 400 max_length past it). */
export const SEARCH_MOST = 100;

/** Whether the person may open Bidhaa: they work on a side. Seeing the products asks no key of its own: whoever works on
 * a side sees what is sold there, as the counter shows every seller the same names and prices (CAT-3). */
export function mayOpenProducts(me: WhoIsHere): boolean {
  return me.permissions.sides.length > 0;
}

/** The products a search finds, a page at a time; every product the person sees for an empty one. Asked once the page
 * knows who is here (`on`). While a new search goes, the last answer stays on the screen (keepPreviousData), so the
 * boxes don't vanish and come back at each pause in the typing; each page keeps the search it answers (`asked`), so
 * what the page says about the boxes on show names their search, not the one on its way (CAT-3's review). */
export function useProducts(asked: string, on: boolean) {
  return useInfiniteQuery({
    queryKey: [...PRODUCTS, "list", asked],
    queryFn: async ({ pageParam }): Promise<ProductsPage> => ({
      ...(await answerOf(
        api.GET("/api/v1/catalog/products/", {
          params: {
            query: {
              ...(asked === "" ? {} : { q: asked }),
              ...(pageParam === null ? {} : { cursor: pageParam }),
            },
          },
        }),
      )),
      asked,
    }),
    initialPageParam: null as string | null,
    // The next page's address, in full; only its cursor is ours to send back.
    getNextPageParam: (last) =>
      last.next ? new URL(last.next).searchParams.get("cursor") : null,
    placeholderData: keepPreviousData,
    enabled: on,
  });
}
