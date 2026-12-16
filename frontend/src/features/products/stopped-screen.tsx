// stopped-screen.tsx — Zisizouzwa tena, at /products/stopped/: the products the shop stopped selling (CAT-9), opened
// from the link at Bidhaa's foot, "Zisizouzwa tena (2)":
//
//   ←  Zisizouzwa tena
//      Bidhaa ambazo duka limeacha kuuza. Fungua moja kuirudisha.
//   Pumba ya mahindi       Vyakula · Tangu 16/12/2026 · Msambazaji ameacha
//   Sabuni ya mbwa         Dawa · Tangu 02/12/2026 · Imeisha muda wake sokoni
//
// Newest stop first, 50 at a time, with Onyesha zaidi, as the server pages them by when they stopped, never by the
// name, which two stopped products can share (StoppedPage). A name opens the product's page, where Rudisha is, under
// when and why it stopped (product-status.tsx): the page is a list to find one, not a second place to act.
//
// An office screen: it asks the server through the store of server answers (rule 5). The server keeps them to the
// sides the person works on: a Vyakula seller never learns a Dawa product was stopped. Seeing them asks no key, as
// Bidhaa.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Card, CardContent } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { TextLink } from "@/components/design/text-link";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { formatDate } from "@/lib/format";

import { productPage, PRODUCTS_PAGE, useStoppedProducts } from "./products";

export function StoppedScreen() {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Asked here, in the part always on the page, and its values handed down (frontend rules).
  const here = who.data !== undefined;
  const list = useStoppedProducts(here);
  const waiting = who.isPending || (here && list.isPending);
  const lines = list.data?.pages.flatMap((page) => page.results);

  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader
        title={t("stoppedList.title")}
        intro={t("stoppedList.intro")}
        fallback={PRODUCTS_PAGE}
      />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in, no network, or the server's own problem; a failed page of more, beside its button below. */}
      <ApiErrorAlert error={who.error} />
      <ApiErrorAlert error={list.isFetchNextPageError ? null : list.error} />
      {who.data && lines !== undefined ? (
        lines.length === 0 ? (
          <p>{t("stoppedList.none")}</p>
        ) : (
          // A list, so a screen reader says how many there are; role="list" written out, as on Bidhaa.
          <ul role="list" className="grid gap-3">
            {lines.map((line) => (
              <li key={line.id}>
                <Card>
                  <CardContent className="grid gap-1">
                    <TextLink href={productPage(line.id)}>{line.name}</TextLink>
                    <p>
                      {[
                        line.sides.join(", "),
                        line.stopped_at === null
                          ? null
                          : t("stoppedList.since", {
                              day: formatDate(
                                line.stopped_at,
                                who.data.shop.timezone,
                              ),
                            }),
                        line.stopped_reason,
                      ]
                        .filter((part) => part !== null && part !== "")
                        .join(" · ")}
                    </p>
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
        )
      ) : null}
      {list.hasNextPage ? (
        <div>
          <Button
            kind="second"
            size="normal"
            disabled={list.isFetchingNextPage}
            onClick={() => void list.fetchNextPage()}
          >
            {t("more")}
          </Button>
        </div>
      ) : null}
      <ApiErrorAlert error={list.isFetchNextPageError ? list.error : null} />
    </div>
  );
}
