// buying-price.tsx — Bei ya kununua: what the shop pays for a product, per base unit, as a card of its own on the
// product's page, with its own Sheet (CAT-5, Jack: a separate card, 18 Dec 2026):
//
//   Bei ya kununua                                                  [Badilisha]
//     TSh 1,100 kwa kg
//     Kuanzia 07/01/2030: TSh 1,180 kwa kg
//
//   Badilisha → Sheet: Badilisha bei ya kununua ya Pumba ya mahindi
//     Kuanzia lini        07/01/2030
//     Bei kwa kg (TSh)    1180                                       [Ghairi] [Hifadhi]
//   → "Bei ya kununua ya Pumba ya mahindi itaanza 07/01/2030." · the card shows it under today's
//
// A card of its own, not a fourth price beside each kipimo: it is one price for the whole product, per base unit (a
// bag's comes from its kilos, STK-3), and it is the one number on the page that only some may see. The server sends it
// only to someone who holds cost.view on every side the product is sold on (`buying`, null otherwise, as a buying price
// never leaves the server for anyone else): with none, there is no card at all, not an empty one, so a seller never
// learns there is something hidden.
//
// Badilisha only for someone the server says may (`may_set_cost`: cost.view and price.change on every side, as setting
// a price one can't read would be setting it blind), and only while the product is sold.
//
// The Sheet's own checks, said at once beside its box in the server's sentences, nothing sent: a day or a price left
// empty, or a price that isn't whole shillings (typedAmount). The server checks the rest: a day gone by, and on the
// demo a seed's product from today (demo.prices_from_tomorrow), each beside its box.
//
// The id is made on the phone (ADR-0007) and sent again with every try of the same boxes: a send whose answer the
// network lost, tried again, gets the page back and saves nothing more (the route's _once). A changed box gets a new id.
// The answer is the product as it is now, put in the store (keepProduct); what happened goes on the page's one line.
// Stopped meanwhile (product.archived), the Sheet closes and the line says so.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type MouseEvent, useId, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, answerOf, ApiRefusal } from "@/api/refusal";
import type { components } from "@/api/schema";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Card, CardContent } from "@/components/design/card";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { CardHeading } from "@/features/workers/card-heading";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { Decimal } from "@/lib/decimal";
import { formatDay, formatMoney } from "@/lib/format";
import { newId } from "@/lib/ids";
import { typedAmount } from "@/lib/typed-amount";
import { useOnline } from "@/offline/network";
import { shopToday } from "@/offline/rules";

import type { NewsLine } from "./news-line";
import type { Checks } from "./product-form";
import { keepProduct, type Product, PRODUCTS, type UnitCode } from "./products";

type NewCost = components["schemas"]["NewCostRequest"];

/** The codes that say the product changed since the page read it: the Sheet closes, and the page reads it again. */
const CHANGED_MEANWHILE = new Set(["product.archived"]);

/** Bei ya kununua, the card and its Sheet, for the page to place; nothing at all for someone the server sends no
 * buying price. What happened goes on the page's line (`news`). */
export function BuyingPrice({
  product,
  timezone,
  news,
}: {
  product: Product;
  timezone: string;
  news: NewsLine;
}) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  const titleId = useId();
  // The shop's today as the Sheet opened, the day its date box starts at; null while it is closed. Read at the tap,
  // never while the page draws (price-sheet.tsx).
  const [openedOn, setOpenedOn] = useState<string | null>(null);
  // The button that opened the Sheet, for the keyboard to come back to after Ghairi.
  const opener = useRef<HTMLButtonElement | null>(null);
  // Whether the last close was a change, for the Sheet to give the keyboard to the line (unit-sheets.tsx).
  const afterChange = useRef(false);

  // No cost.view on every side: the server sent none, and the page shows no sign of one.
  if (product.buying === null) return null;
  const { today, coming } = product.buying;
  const unit = t(`units.${product.base_unit as UnitCode}`);

  function said(sentence: string) {
    afterChange.current = true;
    setOpenedOn(null);
    news.say(sentence);
  }

  function openSheet(event: MouseEvent<HTMLButtonElement>) {
    opener.current = event.currentTarget;
    afterChange.current = false;
    news.clear();
    setOpenedOn(shopToday(timezone, Date.now()));
  }

  return (
    <>
      <Card>
        <CardContent>
          <section aria-labelledby={titleId} className="grid gap-2">
            <CardHeading id={titleId} title={t("buying.title")}>
              {product.may_set_cost && product.status === "active" ? (
                <Button kind="second" size="normal" onClick={openSheet}>
                  {t("change")}
                </Button>
              ) : null}
            </CardHeading>
            <p>
              {today === null ? (
                <span className="text-muted-foreground">
                  {t("buying.none")}
                </span>
              ) : (
                t("buying.perUnit", {
                  amount: formatMoney(new Decimal(today.cost)),
                  unit,
                })
              )}
            </p>
            {/* Those still to come, nearest day first: "Kuanzia 07/01/2030: TSh 1,180 kwa kg". */}
            {coming.map((one) => (
              <p key={one.effective_from} className="text-muted-foreground">
                {t("page.coming", {
                  day: formatDay(one.effective_from),
                  prices: t("buying.perUnit", {
                    amount: formatMoney(new Decimal(one.cost)),
                    unit,
                  }),
                })}
              </p>
            ))}
          </section>
        </CardContent>
      </Card>
      {/* Mounted only while open, so a Sheet closed with Ghairi forgets what was typed. */}
      {openedOn === null ? null : (
        <CostSheet
          product={product}
          unit={unit}
          today={openedOn}
          onDone={said}
          onChangedMeanwhile={(code) => said(codeMessage(codes, code))}
          onCancel={() => {
            setOpenedOn(null);
            // Asked again: a send whose answer was lost may have saved, and the page would not show it.
            void store.invalidateQueries({ queryKey: PRODUCTS });
          }}
          finalFocus={() =>
            afterChange.current ? news.ref.current : opener.current
          }
        />
      )}
    </>
  );
}

function CostSheet({
  product,
  unit,
  today,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  product: Product;
  /** The base unit, as the books name it: "kg". */
  unit: string;
  /** The shop's today, "2026-12-18". */
  today: string;
  onDone: (sentence: string) => void;
  onChangedMeanwhile: (code: string) => void;
  onCancel: () => void;
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();
  const [day, setDay] = useState(today);
  // Starts empty, not at today's: a buying price is typed from the supplier's paper, and one left as it was would
  // write a row that changes nothing.
  const [cost, setCost] = useState("");
  const [own, setOwn] = useState<Checks>({});
  // The last send, so a try of the same boxes sends the same id (see the top).
  const lastSend = useRef<NewCost | null>(null);

  const save = useMutation({
    mutationFn: (body: NewCost) =>
      answerOf(
        api.POST("/api/v1/catalog/products/{id}/cost/", {
          params: { path: { id: product.id } },
          body,
        }),
      ),
    onSuccess: (changed, body) => {
      keepProduct(store, changed);
      onDone(
        body.effective_from === today
          ? t("buying.doneToday", { name: changed.name })
          : t("buying.doneLater", {
              name: changed.name,
              day: formatDay(body.effective_from),
            }),
      );
    },
    onError: (error) => {
      if (!(error instanceof ApiRefusal)) return;
      const said = [
        error.body.code,
        ...Object.values(error.body.fields).flat(),
      ];
      const meanwhile = said.find((code) => CHANGED_MEANWHILE.has(code));
      if (meanwhile !== undefined) {
        void store.invalidateQueries({ queryKey: PRODUCTS });
        onChangedMeanwhile(meanwhile);
      }
    },
  });

  /** The Sheet's main button. */
  function send() {
    // The last send's refusal is about what was sent then: each tap shows only what it finds.
    save.reset();
    const checks: Checks = {};
    if (day.trim() === "") checks.effective_from = "required";
    const amount = typedAmount(cost);
    if (cost.trim() === "") checks.cost = "required";
    else if (amount === null) checks.cost = "product_cost.amount_invalid";
    setOwn(checks);
    if (Object.keys(checks).length > 0 || amount === null) return;
    // The same id for a try of the same boxes; a new one once either changed.
    const last = lastSend.current;
    if (last?.cost !== amount || last.effective_from !== day)
      lastSend.current = { id: newId(), cost: amount, effective_from: day };
    save.mutate(lastSend.current as NewCost);
  }

  const byField = fieldMessages(save.error);
  const saidOf = (name: "effective_from" | "cost") => {
    const code = own[name];
    return code !== undefined ? codeMessage(codes, code) : byField[name];
  };
  const above = aboutTheChange(save.error, ["effective_from", "cost"]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("buying.sheetTitle", { name: product.name })}
      description={t("buying.description")}
      actionLabel={t("buying.save")}
      onAction={send}
      busy={save.isPending}
      // Offline, nothing is sent, so nothing waits unsent while it looks done.
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Field
        label={t("buying.day")}
        hint={t("buying.dayHint")}
        error={saidOf("effective_from")}
        type="date"
        // The phone's calendar offers nothing before the shop's today; the server refuses one anyway.
        min={today}
        value={day}
        onChange={(event) => setDay(event.target.value)}
        autoFocus
      />
      <Field
        label={t("buying.cost", { unit })}
        error={saidOf("cost")}
        value={cost}
        onChange={(event) => setCost(event.target.value)}
        // A number keypad: whole shillings, "1,180" or "1180" (typedAmount).
        inputMode="numeric"
        autoComplete="off"
      />
      {/* Who may; an id taken; no network. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
