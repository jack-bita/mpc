// price-history.tsx — Historia ya bei, at /products/history/?id=…: every price a product has had, and will have, on a
// page of its own (CAT-5, Jack's page-or-Sheet rule), opened from the link at the foot of its page's Vipimo:
//
//   ←  Historia ya bei
//      Pumba ya mahindi
//   Bei za kuuza
//     07/01/2030 · Mfuko 50 kg
//     TSh 68,000 · jumla 65,000 · chini 63,000
//     Meneja · Bei mpya ya msambazaji
//     18/12/2026 · Kilo
//     TSh 1,400
//     Mfumo
//   Bei za kununua                       (only for someone the server sends a buying price)
//     07/01/2030 · TSh 1,180 kwa kg · Imeandikwa
//     Meneja
//
// Newest day first, and on one day the row written last first, as that is the one that counts (CAT-2): the order the
// server pages them in (HistoryPage), 50 at a time, with Onyesha zaidi. Every kipimo's rows, stopped ones too, as a
// stopped kipimo's past prices are still what was charged. Who set a price is its row's own (spec §8, "recorded with a
// name"); the seed's and the system's have none, and say Mfumo.
//
// Bei za kuuza is read by whoever sees the product, as today's prices on Bidhaa are. Bei za kununua only by whoever
// the server sends the product's buying price (`buying`, cost.view on every side): for anyone else the list is never
// even asked for, so no answer to a seller ever carries one (02 §17), and the page shows no sign of it.
//
// An office screen: it asks the server through the store of server answers (rule 5). A product sold on no side the
// person sees is "not found", said as any refusal is.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { type ReactNode, useId } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Card, CardContent } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { CardHeading } from "@/features/workers/card-heading";
import { formatDay } from "@/lib/format";

import { costLine, pricesLine } from "./price-words";
import {
  historyOf,
  type Product,
  productPage,
  PRODUCTS_PAGE,
  useProduct,
} from "./products";

/** Where a buying price came from, as the server names it (ProductCost.source), each with its words in the books. */
const CAME_FROM = ["manual", "delivery", "opening_count", "import"] as const;
type CameFrom = (typeof CAME_FROM)[number];

/** The next page's cursor, from the full address the server gives; only its cursor is ours to send back. */
function nextCursor(last: { next?: string | null }): string | null {
  return last.next ? new URL(last.next).searchParams.get("cursor") : null;
}

/** Every price row of the product's vipimo, a page at a time; asked once its page is read (`on`). */
function usePriceRows(id: string, on: boolean) {
  return useInfiniteQuery({
    queryKey: [...historyOf(id), "prices"],
    queryFn: ({ pageParam }) =>
      answerOf(
        api.GET("/api/v1/catalog/products/{id}/price-history/", {
          params: {
            path: { id },
            query: pageParam === null ? {} : { cursor: pageParam },
          },
        }),
      ),
    initialPageParam: null as string | null,
    getNextPageParam: nextCursor,
    enabled: on,
  });
}

/** Every buying price row of the product, a page at a time; asked only for someone the server sends a buying price. */
function useCostRows(id: string, on: boolean) {
  return useInfiniteQuery({
    queryKey: [...historyOf(id), "costs"],
    queryFn: ({ pageParam }) =>
      answerOf(
        api.GET("/api/v1/catalog/products/{id}/cost-history/", {
          params: {
            path: { id },
            query: pageParam === null ? {} : { cursor: pageParam },
          },
        }),
      ),
    initialPageParam: null as string | null,
    getNextPageParam: nextCursor,
    enabled: on,
  });
}

export function PriceHistoryScreen({ id }: { id: string | null }) {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  const answer = useProduct(id);
  const product = answer.data;
  const waiting = who.isPending || (id !== null && answer.isPending);

  return (
    <div className="grid max-w-2xl gap-6">
      {/* Whose prices, under the title, once the server says it. */}
      <PageHeader
        title={t("history.title")}
        intro={product?.name}
        fallback={id === null ? PRODUCTS_PAGE : productPage(id)}
      />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* An address with no id names none: the page says so, and asks nothing. */}
      {id === null ? <p>{t("page.none")}</p> : null}
      <ApiErrorAlert error={who.error} />
      <ApiErrorAlert error={answer.error} />
      {who.data && product ? <Lists product={product} /> : null}
    </div>
  );
}

/** The two lists, once the product is read: the buying prices only for someone it came with. */
function Lists({ product }: { product: Product }) {
  const t = useTranslations("products");
  const seesCost = product.buying !== null;
  // Asked here, in the part always on the page, and their values handed down (frontend rules).
  const prices = usePriceRows(product.id, true);
  const costs = useCostRows(product.id, seesCost);
  const system = t("history.system");

  return (
    <>
      <HistoryCard
        title={t("history.prices")}
        none={t("history.noPrices")}
        rows={prices.data?.pages.flatMap((page) => page.results)}
        error={prices.error}
        more={prices.hasNextPage}
        moreFailed={prices.isFetchNextPageError}
        fetchingMore={prices.isFetchingNextPage}
        onMore={() => void prices.fetchNextPage()}
        line={(row) => (
          <>
            <p className="font-semibold">
              {[formatDay(row.effective_from), row.unit_name].join(" · ")}
            </p>
            <p>{pricesLine(t, row)}</p>
            <p className="text-muted-foreground">
              {[row.set_by ?? system, row.note]
                .filter((part) => part !== "")
                .join(" · ")}
            </p>
          </>
        )}
      />
      {seesCost ? (
        <HistoryCard
          title={t("history.costs")}
          none={t("history.noCosts")}
          rows={costs.data?.pages.flatMap((page) => page.results)}
          error={costs.error}
          more={costs.hasNextPage}
          moreFailed={costs.isFetchNextPageError}
          fetchingMore={costs.isFetchingNextPage}
          onMore={() => void costs.fetchNextPage()}
          line={(row) => (
            <>
              <p className="font-semibold">
                {[
                  formatDay(row.effective_from),
                  costLine(t, row.cost, product.base_unit),
                  // A source this app doesn't know yet, a newer server's, is left unsaid rather than shown as a code.
                  CAME_FROM.includes(row.came_from as CameFrom)
                    ? t(`history.came.${row.came_from as CameFrom}`)
                    : null,
                ]
                  .filter((part) => part !== null)
                  .join(" · ")}
              </p>
              <p className="text-muted-foreground">{row.set_by ?? system}</p>
            </>
          )}
        />
      ) : null}
    </>
  );
}

/** One list on a card of its own, named by its heading for a screen reader: its rows, a line when there are none, and
 * Onyesha zaidi with a failed page's reason beside it. */
function HistoryCard<Row extends { id: string }>({
  title,
  none,
  rows,
  error,
  more,
  moreFailed,
  fetchingMore,
  onMore,
  line,
}: {
  title: string;
  none: string;
  /** Undefined while the first page is on its way. */
  rows: Row[] | undefined;
  error: Error | null;
  more: boolean;
  moreFailed: boolean;
  fetchingMore: boolean;
  onMore: () => void;
  line: (row: Row) => ReactNode;
}) {
  const t = useTranslations("products");
  const titleId = useId();
  return (
    <Card>
      <CardContent>
        <section aria-labelledby={titleId} className="grid gap-4">
          <CardHeading id={titleId} title={title} />
          {/* The first page failed; a failed page of more, beside its button below. */}
          <ApiErrorAlert error={moreFailed ? null : error} />
          {rows === undefined ? null : rows.length === 0 ? (
            <p className="text-muted-foreground">{none}</p>
          ) : (
            // A list, so a screen reader says how many there are; role="list" written out, as on Bidhaa.
            <ul role="list" className="grid gap-4">
              {rows.map((row) => (
                <li key={row.id} className="grid gap-1">
                  {line(row)}
                </li>
              ))}
            </ul>
          )}
          {more ? (
            <div>
              <Button
                kind="second"
                size="normal"
                disabled={fetchingMore}
                onClick={onMore}
              >
                {t("more")}
              </Button>
            </div>
          ) : null}
          <ApiErrorAlert error={moreFailed ? error : null} />
        </section>
      </CardContent>
    </Card>
  );
}
