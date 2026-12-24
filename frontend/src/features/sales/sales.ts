// sales.ts — the shop's sales as the office reads them (SALE-17): the key that opens them, the page's address, their
// place in the store of server answers, and the three reads: a period's totals, a day's sales, and one sale whole. Which
// period, and how the address writes it, is period.ts.
//
// GET /api/v1/sales/totals/ answers a period's total and each side's; GET /api/v1/sales/sales/ a day's sales, newest
// first, 50 at a time. The database does the adding, and the page adds nothing up (ADR-0024): fifty lines of a long day
// would give a smaller total than the day's. GET /api/v1/sales/sales/{id}/ answers one sale, with its prices and how it
// was paid. All three keep to the sides where the person holds report.view, so a manager of Dawa alone reads Dawa's sales
// and Dawa's total.
//
// While the period holds today, its totals come with when each laptop last sent, as one answer: the page says "imetuma
// 12:06" under the total, and over a total read at 12:00, that would tell Baba that a sale of 12:03 is lost. And one
// timer asks for all that the page shows again, every minute (useAskedEveryMinute).
//
// Not may-sell.ts, beside it, which the counter reads: this file calls the server, which no counter screen may (rule 5).
import {
  focusManager,
  type QueryClient,
  useInfiniteQuery,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect } from "react";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components, operations } from "@/api/schema";
import {
  ASK_AGAIN_EVERY,
  askDeviceHealth,
  DEVICE_HEALTH,
  type DeviceHealth,
} from "@/features/devices/device-health";
import type { Span } from "@/features/meals/meal-money";
import { sidesWhere, type WhoIsHere } from "@/features/people/who-is-here";

export type SaleTotals = components["schemas"]["SaleTotalsAnswer"];
export type SaleRow = components["schemas"]["SaleRow"];
export type Sale = components["schemas"]["Sale"];
type SalesAnswer = components["schemas"]["PaginatedSaleRowList"];

/** The key that shows a side's sales: the Owner's and the Manager's, not the seller's (03 §5.8). */
export const SEES_REPORTS = "report.view";

/** The sales' place in the store of server answers. */
export const SALES = ["sales"] as const;

/** Mauzo's own address, and the office home's button's. The counter's Uza is /sale/ (may-sell.ts). */
export const SALES_PAGE = "/sales/";

/** One sale's own page. The id in the query, as the app has no [id] pages (sales/view/page.tsx). */
export function salePage(id: string): string {
  return `/sales/view/?id=${id}`;
}

/** Whether the person may open Mauzo: report.view on some side. Held on the whole shop, it is on every side too. */
export function maySeeSales(me: WhoIsHere): boolean {
  return sidesWhere(me, SEES_REPORTS).length > 0;
}

/** What a row of a period stands for: a day; or a month, for a year. */
export type RowsBy = NonNullable<
  operations["sales_totals_list"]["parameters"]["query"]["by"]
>;

/** When each laptop last sent, as the server says now; or, when it can't say, as it last did, which still holds for a
 * total read after it; or `null`, when it never did. A failure here is no reason to show no total. */
async function whenLaptopsSent(
  store: QueryClient,
): Promise<DeviceHealth[] | null> {
  try {
    return await store.fetchQuery({
      queryKey: DEVICE_HEALTH,
      queryFn: askDeviceHealth,
      // The total waits for it, so no second try: the next minute is one.
      retry: false,
    });
  } catch {
    return store.getQueryData<DeviceHealth[]>(DEVICE_HEALTH) ?? null;
  }
}

/** Asks again for all of Mauzo that is on show: the totals, with the laptops' times, and the day's sales. */
export function useAskAgain(): () => Promise<void> {
  const store = useQueryClient();
  return () => askAgain(store);
}

const askAgain = (store: QueryClient) =>
  store.refetchQueries(
    { queryKey: SALES, type: "active" },
    // One already on its way is left to come: Onyesha zaidi's next sales, too.
    { cancelRefetch: false },
  );

/** Asks for all of it again every minute while the period holds today (`live`), and not once it is over. By one timer for
 * the whole page: TanStack gives each read its own, which starts over at that read's own answer, so they would drift
 * apart, and after a Jaribu tena stay apart (the review). As TanStack's, it rests while the page is out of sight, where
 * nobody reads it: the store asks again as the page comes back. */
export function useAskedEveryMinute(live: boolean): void {
  const store = useQueryClient();
  useEffect(() => {
    if (!live) return;
    const timer = setInterval(() => {
      if (focusManager.isFocused()) void askAgain(store);
    }, ASK_AGAIN_EVERY);
    return () => clearInterval(timer);
  }, [live, store]);
}

/** The total from one day to another, both counted, each side's, and a row per day or month that sold, from the store of
 * server answers; nothing is asked until the page knows which days, and that the person may see them (`null`). While the
 * period holds today (`live`), `laptops` says when each last sent, or `null` when the server can't say; it is undefined
 * when nobody asked, the period being over. */
export function useSaleTotals(span: Span | null, by: RowsBy, live: boolean) {
  return useQuery({
    queryKey: [...SALES, "totals", span?.first, span?.last, by],
    queryFn: async ({ client }) => {
      // The times first, and only then the total: a sale that lands between the two is in the total, though its laptop's
      // time doesn't say so yet. The other way round, a time would stand over a total without that sale.
      const laptops = live ? await whenLaptopsSent(client) : undefined;
      const totals = await answerOf(
        api.GET("/api/v1/sales/totals/", {
          // Never null here: the query runs only once `enabled`.
          params: {
            query: { first: span?.first ?? "", last: span?.last ?? "", by },
          },
        }),
      );
      return { ...totals, laptops };
    },
    enabled: span !== null,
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

/** One sale whole, for its own page, from the store of server answers; nothing is asked until the page knows which, and
 * that the person may see sales. */
export function useSale(id: string | null, on: boolean) {
  return useQuery({
    queryKey: [...SALES, "one", id],
    queryFn: () =>
      answerOf(
        api.GET("/api/v1/sales/sales/{id}/", {
          // Never null here: the query runs only once `enabled`.
          params: { path: { id: id ?? "" } },
        }),
      ),
    enabled: id !== null && on,
  });
}
