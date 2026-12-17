// edit-product-screen.tsx — Badilisha Pumba ya mahindi, at /products/edit/?id=…: Badilisha's form on a page of its own
// (CAT-9), as every long form is (UI-11), opened from Badilisha on Taarifa zake's heading row on the product's page.
//
// The form itself is change-product-form.tsx: its boxes, the version it sends, and the refusals beside their boxes.
// This page gives it a title, the product, the shop's tags, and says what happens once it is done.
//
// Done, in any of three ways, it goes where the page's arrow goes, back to the product's page (backToProduct), and
// leaves its line there, with the keyboard on it (page-news.ts): "Pumba ya mahindi nyeupe imebadilishwa."; with every
// box as it was, "Hukubadilisha chochote."; or, someone else having changed or stopped it since the form opened, the
// sentence that says so, as the product's page reads it again. No Ghairi: the arrow leaves with nothing sent.
//
// The form opens on a read of the product made since this page opened (isFetchedAfterMount), never a copy the store
// kept from an earlier visit: the version the form sends back decides whose change wins, and an old copy may be older
// than the last change.
//
// A page opened from its address for a product it can't change says why in place of the form, in the server's own
// sentence, as the product's page offers no Badilisha there: someone without product.manage on every side it is sold
// on (`may_change`, permission_denied), or a stopped product (product.archived), brought back first. A product sold on
// no side the person sees is "not found", said as any refusal is.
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

import { ChangeProductForm } from "./change-product-form";
import { leaveNews } from "./page-news";
import {
  backToProduct,
  type Product,
  productPage,
  PRODUCTS_PAGE,
  type Tag,
  useProduct,
  useTags,
} from "./products";

export function EditProductScreen({ id }: { id: string | null }) {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const codes = useCodeWords();
  const who = useWhoIsHere();
  const answer = useProduct(id);
  // Read since this page opened: not a copy the store kept from before (see the top).
  const fresh = answer.data !== undefined && answer.isFetchedAfterMount;
  const product = fresh ? answer.data : undefined;
  // The tags only for a form that will show, as Bidhaa mpya asks them only for someone who may add.
  const formShows =
    product !== undefined && product.may_change && product.status === "active";
  const tags = useTags(formShows);
  // Until each answers, through the store's own tries too; a read that failed for good waits no more, and its refusal
  // shows. With no id, nothing is asked, so nothing is waited for.
  const waiting =
    who.isPending ||
    (id !== null && !fresh && answer.error === null) ||
    (formShows && tags.isPending);

  return (
    <div className="grid max-w-2xl gap-6">
      {/* "Badilisha Pumba ya mahindi" once it is read; until then "Bidhaa". From a bookmark, the arrow leads to its
          page, where Badilisha is. */}
      <PageHeader
        title={
          answer.data ? t("edit.title", { name: answer.data.name }) : t("title")
        }
        fallback={id === null ? PRODUCTS_PAGE : productPage(id)}
        // In this page's place, as Hifadhi goes: the form never stays in the history (page-header.tsx).
        fallbackInPlace
      />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {id === null ? <p>{t("page.none")}</p> : null}
      {/* Not logged in, no network, the server's own problem; "not found"; or the tags' read refused. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !waiting ? <ApiErrorAlert error={answer.error} /> : null}
      <ApiErrorAlert error={tags.error} />
      {who.data && product && !waiting ? (
        !product.may_change ? (
          <p>{codeMessage(codes, "permission_denied")}</p>
        ) : product.status !== "active" ? (
          <p>{codeMessage(codes, "product.archived")}</p>
        ) : tags.data ? (
          // A form of its own for each product: as the browser's back and forward move the address between two of
          // these pages, Pumba's boxes and version never go to another.
          <Change key={product.id} product={product} tags={tags.data.tags} />
        ) : null
      ) : null}
    </div>
  );
}

/** The form, for one product, and where it goes once done. */
function Change({ product, tags }: { product: Product; tags: Tag[] }) {
  const t = useTranslations("products");
  const router = useRouter();
  // Done once: Hifadhi is on again as soon as its answer comes, a moment before the move, so a second tap can send
  // again. Ignored, it never goes back twice, past the product's page to Bidhaa, nor leaves a second line, as a second
  // Hifadhi's version_conflict would (edit-worker-screen.tsx).
  const done = useRef(false);

  /** Done: the line for the product's page, then back to it; once. */
  function back(sentence: string) {
    if (done.current) return;
    done.current = true;
    leaveNews({ product: product.id, sentence });
    backToProduct(router, product.id);
  }

  return (
    <Card>
      <CardContent>
        <ChangeProductForm
          product={product}
          tags={tags}
          // The product as the server answered: its name as it is now.
          onDone={(changed) => back(t("edit.done", { name: changed.name }))}
          onNothingChanged={() => back(t("edit.nothingChanged"))}
          onChangedMeanwhile={back}
        />
      </CardContent>
    </Card>
  );
}
