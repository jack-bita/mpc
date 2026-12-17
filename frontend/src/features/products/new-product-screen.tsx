// new-product-screen.tsx — Bidhaa mpya, at /products/new/: a new product, its sides, its Lebo and each kipimo with
// today's price, on a page of its own, as every long form is (UI-11), opened from Ongeza on Bidhaa's title row (CAT-4).
// The boxes are product-form.tsx; this page gives them a title, the sides the person may add on, the shop's tags, and
// says what happens once they are saved.
//
// Hifadhi lands on the new product's own page, in this page's place (router.replace), with "Pumba ya mahindi
// imeongezwa." there (page-news.ts): the arrow on the product's page then leads to Bidhaa, never back into a form
// already sent. No Ghairi: the arrow leaves with nothing sent, the page's one way back (Jack, OPS-13).
//
// Behind product.manage and price.change on a side at least, as Ongeza is (sidesToAddOn): someone without them, who came
// by the address, sees the server's own sentence for a missing key, and no form, rather than boxes the server would
// refuse at the end.
//
// An office screen: it asks the server through the store of server answers (rule 5). The form waits for the tags, as
// its Lebo boxes are drawn from them; a failed read of the tags shows its reason, and no form.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useRouter } from "next/navigation";
import { useRef } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { Card, CardContent } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { codeMessage, useCodeWords } from "@/i18n/codes";

import { leaveNews } from "./page-news";
import { ProductForm } from "./product-form";
import {
  mayAddProducts,
  productPage,
  PRODUCTS_PAGE,
  sidesToAddOn,
  useTags,
} from "./products";

export function NewProductScreen() {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const codes = useCodeWords();
  const router = useRouter();
  const who = useWhoIsHere();
  const may = who.data !== undefined && mayAddProducts(who.data);
  // Asked here, in the part always on the page, and handed down as values (frontend rules); only for someone who may.
  const tags = useTags(may);
  const waiting = who.isPending || (may && tags.isPending);
  // Done once: Hifadhi is on again as soon as its answer comes, a moment before the move, so a second tap can send
  // again; its answer, for the same ids, is the same product, and never moves the page twice nor leaves a second line
  // (new-worker-screen.tsx).
  const done = useRef(false);

  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader
        title={t("newTitle")}
        fallback={PRODUCTS_PAGE}
        // In this page's place, as Hifadhi goes: the form never stays in the history (page-header.tsx).
        fallbackInPlace
      />
      {/* On the page from the start, only its words change, as on Bidhaa. */}
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in, no network, or the server's own problem; or the tags' read refused. */}
      <ApiErrorAlert error={who.error} />
      <ApiErrorAlert error={tags.error} />
      {who.data && !waiting ? (
        !may ? (
          <p>{codeMessage(codes, "permission_denied")}</p>
        ) : tags.data ? (
          <Card>
            <CardContent>
              <ProductForm
                sides={sidesToAddOn(who.data)}
                tags={tags.data.tags}
                onSaved={(product) => {
                  if (done.current) return;
                  done.current = true;
                  leaveNews({
                    product: product.id,
                    sentence: t("added", { name: product.name }),
                  });
                  router.replace(productPage(product.id));
                }}
              />
            </CardContent>
          </Card>
        ) : null
      ) : null}
    </div>
  );
}
