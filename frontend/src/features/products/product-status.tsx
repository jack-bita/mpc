// product-status.tsx — Acha kuuza and Rudisha on a product's own page (CAT-9): each a Sheet that asks why (T3), as a
// worker's Simamisha does (UI-10), and the page stays, with one line that says what happened (Jack: A, 16 Dec 2026):
//
//   sold:      … Vipimo na bei za leo …            [Acha kuuza]   (red: it leaves every counter)
//   stopped:   Haiuzwi tena  Tangu 16/12/2026 · Sababu Msambazaji ameacha                [Rudisha]
//
// So a wrong tap is undone on the same page: once stopped, the page shows when and why, and Rudisha under it; once
// back, Badilisha and Acha kuuza again. Never deleted (rule 7): a stopped product keeps its rows, and comes back on
// the sides it was sold on.
//
// Each sheet sends the version the page was read at and why. The answer is the product as it is now, put in the store
// (keepProduct), so the page changes at once; Bidhaa, its count of stopped products and Zisizouzwa tena ask again.
// Refused because the product changed since the page read it (version_conflict), or was stopped or brought back
// meanwhile (product.archived, product.not_archived), the sheet closes, the line says so in the server's words, and the
// page reads the product again. No reason is said beside Sababu (product.reason_required), the form's own check first;
// a name another product took since the stop (product.name_taken, Rudisha only) says what to do inside the sheet;
// the rest shows above the sheet's buttons: on the demo, the seed's products (demo.products_fixed), who may, no network.
//
// Only for someone the server says may change it (`may_change`: product.manage on every side it is sold on); the stop
// itself, when and why, shows to anyone who sees the product.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useId, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheWholeRequest, answerOf, ApiRefusal } from "@/api/refusal";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Alert, AlertDescription } from "@/components/design/alert";
import { Button } from "@/components/design/button";
import { Card, CardContent } from "@/components/design/card";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { CardHeading } from "@/features/workers/card-heading";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { formatDate } from "@/lib/format";
import { useOnline } from "@/offline/network";

import { keepProduct, type Product, PRODUCTS } from "./products";

/** Acha kuuza or Rudisha. */
type Action = "stop" | "back";

/** The codes that say the product changed since the page read it: the sheet closes, and the page reads it again. */
const CHANGED_MEANWHILE = new Set([
  "version_conflict",
  "product.archived",
  "product.not_archived",
]);

/** The page's half of Acha kuuza and Rudisha: the line, the stop, the button and the sheet, each placed by the page. */
export function useProductStatus(product: Product, timezone: string) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  const [open, setOpen] = useState<Action | null>(null);
  const [news, setNews] = useState<string | null>(null);
  const newsLine = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  // Whether the last close was a change, for the sheet to give the keyboard to the line: read as the sheet goes, which
  // is after the draw that took it away, so a ref, not the state (worker-actions.tsx).
  const afterChange = useRef(false);

  function said(sentence: string) {
    afterChange.current = true;
    setOpen(null);
    setNews(sentence);
  }

  function openSheet(action: Action) {
    afterChange.current = false;
    setNews(null);
    setOpen(action);
  }

  function cancelled() {
    setOpen(null);
    // Asked again: a send whose answer was lost may have stopped it, and the page would go on offering Acha kuuza.
    void store.invalidateQueries({ queryKey: PRODUCTS });
  }

  const may = product.may_change;
  const button = (action: Action) => (
    // Stopping takes it off every counter: the danger kind, as a worker's Ameondoka. Bringing back is the second.
    <Button
      ref={opener}
      kind={action === "stop" ? "danger" : "second"}
      onClick={() => openSheet(action)}
    >
      {t(`${action}.button`)}
    </Button>
  );

  return {
    /** The line, always on the page, empty and hidden until something happens: a role="status" box is read when its
     * words change, and one that appears with them in it may not be (offline-banner.tsx). */
    newsLine: (
      <div
        ref={newsLine}
        tabIndex={-1}
        className={news ? "outline-none" : "sr-only"}
      >
        <Alert kind="info">
          {news ? <AlertDescription>{news}</AlertDescription> : null}
        </Alert>
      </div>
    ),
    /** Haiuzwi tena, when and why, with Rudisha: only for a stopped product. */
    stopped:
      product.status === "archived" ? (
        <Stopped product={product} timezone={timezone}>
          {may ? button("back") : null}
        </Stopped>
      ) : null,
    /** Acha kuuza: only for a product sold, to someone who may. */
    stopButton:
      product.status === "active" && may ? <div>{button("stop")}</div> : null,
    /** Mounted only while open, so a sheet closed with Ghairi forgets what was typed (worker-actions.tsx). */
    sheet:
      open === null ? null : (
        <StatusSheet
          action={open}
          product={product}
          onDone={(changed) => said(t(`${open}.done`, { name: changed.name }))}
          onChangedMeanwhile={(code) => said(codeMessage(codes, code))}
          onCancel={cancelled}
          // After a change, the line; after Ghairi, the very button that opened it.
          finalFocus={() =>
            afterChange.current ? newsLine.current : opener.current
          }
        />
      ),
  };
}

/** Haiuzwi tena: since when, and why, as label and value pairs; and Rudisha, for someone who may. */
function Stopped({
  product,
  timezone,
  children,
}: {
  product: Product;
  timezone: string;
  children: ReactNode;
}) {
  const t = useTranslations("products");
  const titleId = useId();
  return (
    <Card>
      <CardContent>
        <section aria-labelledby={titleId} className="grid gap-4">
          <CardHeading id={titleId} title={t("stopped.title")} />
          {/* One stopped by hand, with no audit line, says only that it is stopped. */}
          {product.stopped_at !== null ? (
            <dl className="grid gap-4">
              <div className="grid gap-1">
                <dt className="text-muted-foreground">{t("stopped.since")}</dt>
                <dd className="font-semibold">
                  {formatDate(product.stopped_at, timezone)}
                </dd>
              </div>
              <div className="grid gap-1">
                <dt className="text-muted-foreground">{t("stopped.reason")}</dt>
                <dd className="font-semibold">{product.stopped_reason}</dd>
              </div>
            </dl>
          ) : null}
          {children ? <div>{children}</div> : null}
        </section>
      </CardContent>
    </Card>
  );
}

/** Acha kuuza or Rudisha, in a sheet over the product's page. */
function StatusSheet({
  action,
  product,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  action: Action;
  product: Product;
  /** Done: the product as the server answered. */
  onDone: (product: Product) => void;
  /** The product changed since the page read it: the server's code. */
  onChangedMeanwhile: (code: string) => void;
  /** Ghairi or Esc. */
  onCancel: () => void;
  /** Where the keyboard goes as the sheet goes (sheet.tsx). */
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();
  const [reason, setReason] = useState("");
  const [ownCheck, setOwnCheck] = useState<string | null>(null);

  const change = useMutation({
    mutationFn: (why: string) => {
      const request = {
        params: { path: { id: product.id } },
        body: { version: product.version, reason: why },
      };
      return answerOf(
        action === "stop"
          ? api.POST("/api/v1/catalog/products/{id}/archive/", request)
          : api.POST("/api/v1/catalog/products/{id}/bring-back/", request),
      );
    },
    onSuccess: (changed) => {
      // The product as it is now, on its page at once; Bidhaa, its count and Zisizouzwa tena asked again, never the
      // page's own read, which could bring an older answer back over this one (keepProduct).
      keepProduct(store, changed);
      onDone(changed);
    },
    onError: (error) => {
      if (
        error instanceof ApiRefusal &&
        CHANGED_MEANWHILE.has(error.body.code)
      ) {
        void store.invalidateQueries({ queryKey: PRODUCTS });
        onChangedMeanwhile(error.body.code);
      }
    },
  });

  /** The sheet's main button, or Enter in the box. */
  function send() {
    // The last send's refusal is about what was sent then: each tap shows only what it finds.
    change.reset();
    // Spaces alone are no reason, as the server says too.
    const why = reason.trim();
    if (why === "") {
      setOwnCheck("product.reason_required");
      return;
    }
    setOwnCheck(null);
    change.mutate(why);
  }

  // Where each refusal shows: no reason beside Sababu; a name taken since, with what to do; the rest above the buttons.
  const byField = fieldMessages(change.error);
  const nameTaken =
    change.error instanceof ApiRefusal &&
    (change.error.body.fields.name ?? []).includes("product.name_taken");
  const above =
    nameTaken || byField.reason !== undefined
      ? null
      : aboutTheWholeRequest(change.error);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t(`${action}.title`, { name: product.name })}
      description={t(`${action}.description`)}
      // Names the action, as the last tap should say what it does (UI-10); red for Acha kuuza.
      actionLabel={t(`${action}.button`)}
      actionKind={action === "stop" ? "danger" : "main"}
      onAction={send}
      // Held while it is sent, so a second tap sends nothing, and the sheet stays until its answer comes.
      busy={change.isPending}
      // Offline, nothing is sent, so nothing waits unsent while it looks done.
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Field
        label={t("statusReason")}
        hint={t(`${action}.reasonHint`)}
        error={
          ownCheck !== null ? codeMessage(codes, ownCheck) : byField.reason
        }
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        autoComplete="off"
        // As the audit line keeps it (ProductReasonSerializer, 500 characters).
        maxLength={500}
        // The person just asked for this sheet: the keyboard starts in its box.
        autoFocus
      />
      {nameTaken ? (
        <Alert kind="danger">
          <AlertDescription>{t("back.nameTaken")}</AlertDescription>
        </Alert>
      ) : null}
      {/* On the demo, the seed's products; who may; no network; the server's own problem. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
