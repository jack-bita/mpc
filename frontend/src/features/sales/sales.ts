// sales.ts — the shop's sales as the office reads them (SALE-17): the key that opens them, the page's address, their
// place in the store of server answers, and the two reads a day needs.
//
// GET /api/v1/sales/totals/ answers a period's total and each side's; GET /api/v1/sales/sales/ a day's sales, newest
// first, 50 at a time. The database does the adding, and the page adds nothing up (ADR-0024): fifty lines of a long day
// would give a smaller total than the day's. Both keep to the sides where the person holds report.view, so a manager of
// Dawa alone reads Dawa's sales and Dawa's total.
//
// Not may-sell.ts, beside it, which the counter reads: this file calls the server, which no counter screen may (rule 5).
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components } from "@/api/schema";
import { sidesWhere, type WhoIsHere } from "@/features/people/who-is-here";

export type SaleTotals = components["schemas"]["SaleTotalsAnswer"];
export type SaleRow = components["schemas"]["SaleRow"];
type SalesAnswer = components["schemas"]["PaginatedSaleRowList"];

/** The key that shows a side's sales: the Owner's and the Manager's, not the seller's (03 §5.8). */
export const SEES_REPORTS = "report.view";

/** The sales' place in the store of server answers. */
export const SALES = ["sales"] as const;

/** Mauzo's own address, and the office home's button's. The counter's Uza is /sale/ (may-sell.ts). */
export const SALES_PAGE = "/sales/";

/** The address's name for the day on show: /sales/?day=2026-12-22. */
export const DAY_PARAM = "day";

/** Whether the person may open Mauzo: report.view on some side. Held on the whole shop, it is on every side too. */
export function maySeeSales(me: WhoIsHere): boolean {
  return sidesWhere(me, SEES_REPORTS).length > 0;
}

/** A day's total and each side's, from the store of server answers; nothing is asked until the page knows which day,
 * and that the person may see it (`null`). */
export function useDayTotals(day: string | null) {
  return useQuery({
    queryKey: [...SALES, "totals", day],
    queryFn: () =>
      answerOf(
        api.GET("/api/v1/sales/totals/", {
          // Never null here: the query runs only once `enabled`.
          params: { query: { first: day ?? "", last: day ?? "", by: "day" } },
        }),
      ),
    enabled: day !== null,
  });
}

/** A day's sales, a page after another, from the store of server answers; nothing is asked for `null`, as above. */
export function useDaySales(day: string | null) {
  return useInfiniteQuery({
    queryKey: [...SALES, "day", day],
    queryFn: ({ pageParam }): Promise<SalesAnswer> =>
      answerOf(
        api.GET("/api/v1/sales/sales/", {
          params: {
            query: {
              day: day ?? "",
              ...(pageParam === null ? {} : { cursor: pageParam }),
            },
          },
        }),
      ),
    initialPageParam: null as string | null,
    // The next page's address, in full; only its cursor is ours to send back.
    getNextPageParam: (last) =>
      last.next ? new URL(last.next).searchParams.get("cursor") : null,
    enabled: day !== null,
  });
}
