// price-sheet.tsx — Badilisha bei: new prices for a product's vipimo, all from one day, in one Sheet over its page (CAT-5,
// Jack: one Sheet for every kipimo, 18 Dec 2026):
//
//   Vipimo na bei za leo                              [Badilisha bei] [Ongeza kipimo]
//
//   Badilisha bei → Sheet: Badilisha bei za Pumba ya mahindi
//     Kuanzia lini   07/01/2030
//     Mfuko 50 kg    Bei ya rejareja 68000 · Bei ya jumla 65000 · Bei ya chini kabisa 63000
//     Kilo           Bei ya rejareja 1450  · Bei ya jumla –     · Bei ya chini kabisa –
//     Sababu         Bei mpya ya msambazaji                                        [Ghairi] [Hifadhi]
//   → "Bei mpya za Pumba ya mahindi zitaanza 07/01/2030." · under each kipimo, "Kuanzia 07/01/2030: TSh 68,000 · …"
//
// One start day for every kipimo, so the bag and the kilo never disagree on any day; one Hifadhi saves every price or
// none (change_prices). The boxes show the prices that would count on the chosen day, today's first, and follow the
// day as it changes, those not typed in yet. Only a kipimo whose boxes the person typed in is sent, and only if what
// was typed differs from that day's prices: a kipimo left alone keeps its price, a price to come included. Sending
// the boxes as they were shown would write today's prices again on Monday, over the supplier's raise, with nobody
// asking for it (CAT-5's review). A coming price is taken back on purpose: pick its day, and type the numbers that
// should hold then, as the row written last on a day counts (CAT-2). With nothing changed, the Sheet says so and sends
// nothing. A kipimo with no price yet may get its first here; its boxes left empty, it is left alone. Stopped vipimo
// are not offered: they are off every counter.
//
// What the Sheet can see itself is said at once, beside its box, in the server's own sentences, and nothing is sent: a
// day left empty, a retail price left empty or a price that isn't whole shillings (typedAmount). The server checks the
// rest, P2's order of the three prices and a day gone by among them, and on the demo a seed's product from today and a
// note (demo.prices_from_tomorrow, demo.no_note): each beside its box, a kipimo's by its place in what was sent
// (`prices.0.floor`), which the Sheet maps back to the kipimo it sent there.
//
// The ids are made on the phone (ADR-0007), one per price, and sent again with every try of the same boxes: a send whose
// answer the network lost, tried again, gets the page back and saves nothing more (the route's _once). A changed box
// gets new ids.
//
// The answer is the product as it is now, put in the store (keepProduct), so the page shows the coming prices at once;
// what happened goes on the page's one line (news-line.tsx). Stopped meanwhile (product.archived), or a kipimo stopped
// meanwhile (selling_unit.archived), the Sheet closes and the line says so.
//
// Only for someone the server says may (`may_change_prices`: price.change on every side the product is sold on, which
// the screen can't tell alone), and only while the product is sold.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type MouseEvent, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, answerOf, ApiRefusal } from "@/api/refusal";
import type { components } from "@/api/schema";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Alert, AlertDescription } from "@/components/design/alert";
import { Button } from "@/components/design/button";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { Decimal } from "@/lib/decimal";
import { formatDay } from "@/lib/format";
import { newId } from "@/lib/ids";
import { typedAmount } from "@/lib/typed-amount";
import { useOnline } from "@/offline/network";
import { shopToday } from "@/offline/rules";

import type { NewsLine } from "./news-line";
import type { Checks } from "./product-form";
import { keepProduct, type Product, PRODUCTS } from "./products";
import type { Unit } from "./unit-sheets";

type ChangedPrices = components["schemas"]["ChangedPricesRequest"];
type SentPrice = ChangedPrices["prices"][number];

/** A kipimo's three boxes, as typed. */
type Boxes = { retail: string; jumla: string; floor: string };
const PRICE_BOXES = ["retail", "jumla", "floor"] as const;

/** Three prices as the server writes them, or null for a kipimo with none. */
type Prices = { retail: string; jumla: string | null; floor: string | null };

/** The codes that say the product or a kipimo changed since the page read it: the Sheet closes, and the page reads it
 * again. A stopped kipimo comes beside its place in the list (`prices.0`), so the fields are read too. */
const CHANGED_MEANWHILE = new Set([
  "product.archived",
  "selling_unit.archived",
]);

/** The page's half of Badilisha bei: the button and the Sheet, each placed by the page; what happened goes on the
 * page's line (`news`). */
export function usePriceSheet(
  product: Product,
  timezone: string,
  news: NewsLine,
) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  // The shop's today as the Sheet opened, the day its date box starts at; null while it is closed. Read at the tap,
  // never while the page draws, as a clock read then would differ between two draws.
  const [openedOn, setOpenedOn] = useState<string | null>(null);
  // The button that opened the Sheet, for the keyboard to come back to after Ghairi.
  const opener = useRef<HTMLButtonElement | null>(null);
  // Whether the last close was a change, for the Sheet to give the keyboard to the line (unit-sheets.tsx).
  const afterChange = useRef(false);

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

  return {
    /** Badilisha bei, on Vipimo's heading row: only while it is sold and has a kipimo, to someone who may. */
    button:
      product.status === "active" &&
      product.may_change_prices &&
      product.units.length > 0 ? (
        <Button kind="second" size="normal" onClick={openSheet}>
          {t("priceSheet.button")}
        </Button>
      ) : null,
    /** Mounted only while open, so a Sheet closed with Ghairi forgets what was typed. */
    sheet:
      openedOn === null ? null : (
        <PriceSheet
          product={product}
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
      ),
  };
}

/** Whole shillings as a box shows them: "65000" of "65000.00". */
function asTyped(amount: string | null): string {
  return amount === null ? "" : new Decimal(amount).toFixed(0);
}

/** A kipimo's boxes as they open for `day`: the prices that would count then, or empty for a kipimo with none. */
function boxesOn(unit: Unit, day: string): Boxes {
  const prices = pricesOn(unit, day);
  return {
    retail: asTyped(prices?.retail ?? null),
    jumla: asTyped(prices?.jumla ?? null),
    floor: asTyped(prices?.floor ?? null),
  };
}

/** The prices that would count for `unit` on `day`, a shop's day: the latest of those to come that has started by
 * then (they come nearest first), else today's; null for a kipimo with none. */
function pricesOn(unit: Unit, day: string): Prices | null {
  const started = unit.coming.filter((one) => one.effective_from <= day).at(-1);
  if (started !== undefined) return started;
  return unit.retail === null
    ? null
    : { retail: unit.retail, jumla: unit.jumla, floor: unit.floor };
}

/** Whether the typed prices, read for sending, are the very prices `before` holds, compared as numbers. */
function samePrices(typed: Prices, before: Prices): boolean {
  const same = (a: string | null, b: string | null) =>
    a === null || b === null ? a === b : new Decimal(a).eq(new Decimal(b));
  return (
    same(typed.retail, before.retail) &&
    same(typed.jumla, before.jumla) &&
    same(typed.floor, before.floor)
  );
}

function PriceSheet({
  product,
  today,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  product: Product;
  /** The shop's today, "2026-12-18". */
  today: string;
  /** Done: the line to say. */
  onDone: (sentence: string) => void;
  /** The product or a kipimo changed since the page read it: the server's code. */
  onChangedMeanwhile: (code: string) => void;
  /** Ghairi or Esc. */
  onCancel: () => void;
  /** Where the keyboard goes as the Sheet goes (sheet.tsx). */
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();
  // The vipimo as the page read them, kept for the Sheet's life: a new read of the page meanwhile changes nothing here.
  const [units] = useState(() => product.units);
  const [day, setDay] = useState(today);
  const [note, setNote] = useState("");
  // Each kipimo's boxes, opened at the prices of the Sheet's today: on a page left open overnight, a price that has
  // started since shows, not the one the page read yesterday.
  const [typed, setTyped] = useState<Record<string, Boxes>>(() =>
    Object.fromEntries(units.map((unit) => [unit.id, boxesOn(unit, today)])),
  );
  // The vipimo whose boxes the person typed in: only they are sent, and they keep what was typed as the day changes.
  const [touched, setTouched] = useState<ReadonlySet<string>>(new Set());
  const [own, setOwn] = useState<Checks>({});
  const [nothing, setNothing] = useState(false);
  // The vipimo of the last send, in its order: the server names a kipimo's mistake by its place there (`prices.0`).
  const [sentUnits, setSentUnits] = useState<string[]>([]);
  // The last send: what it carried, and its ids, so a try of the same boxes sends the same ids (see the top).
  const lastSend = useRef<{ carried: string; body: ChangedPrices } | null>(
    null,
  );

  const save = useMutation({
    mutationFn: (body: ChangedPrices) =>
      answerOf(
        api.POST("/api/v1/catalog/products/{id}/prices/", {
          params: { path: { id: product.id } },
          body,
        }),
      ),
    onSuccess: (changed, body) => {
      // The product as it is now, on its page at once (keepProduct).
      keepProduct(store, changed);
      onDone(
        body.effective_from === today
          ? t("priceSheet.doneToday", { name: changed.name })
          : t("priceSheet.doneLater", {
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

  function change(unitId: string, part: Partial<Boxes>) {
    setTouched((all) => new Set(all).add(unitId));
    setTyped((all) => ({
      ...all,
      [unitId]: { ...(all[unitId] as Boxes), ...part },
    }));
  }

  /** A new start day: the boxes nobody typed in show that day's prices, so what the Sheet shows is what it keeps. */
  function changeDay(next: string) {
    setDay(next);
    // An empty day box shows nothing new: it is said beside the box at Hifadhi.
    if (next.trim() === "") return;
    setTyped((all) =>
      Object.fromEntries(
        units.map((unit) => [
          unit.id,
          touched.has(unit.id) ? (all[unit.id] as Boxes) : boxesOn(unit, next),
        ]),
      ),
    );
  }

  /** The Sheet's main button. */
  function send() {
    // The last send's refusal is about what was sent then: each tap shows only what it finds.
    save.reset();
    setNothing(false);
    const checks: Checks = {};
    if (day.trim() === "") checks.effective_from = "required";
    const rows: Omit<SentPrice, "price_id">[] = [];
    for (const unit of units) {
      // Left alone: never sent, whatever day is picked, so a price to come is never taken back by accident.
      if (!touched.has(unit.id)) continue;
      const boxes = typed[unit.id] as Boxes;
      const before = pricesOn(unit, day);
      const empty = PRICE_BOXES.every((name) => boxes[name].trim() === "");
      // A kipimo with no price, its boxes left empty, is left alone: nothing to change.
      if (before === null && empty) continue;
      const retail = typedAmount(boxes.retail);
      // jumla and the floor may stay empty: none, as the server keeps it. Typed, they must be money.
      const jumla = boxes.jumla.trim() === "" ? null : typedAmount(boxes.jumla);
      const floor = boxes.floor.trim() === "" ? null : typedAmount(boxes.floor);
      if (boxes.retail.trim() === "") checks[`${unit.id}.retail`] = "required";
      else if (retail === null)
        checks[`${unit.id}.retail`] = "price.retail_invalid";
      if (boxes.jumla.trim() !== "" && jumla === null)
        checks[`${unit.id}.jumla`] = "price.jumla_invalid";
      if (boxes.floor.trim() !== "" && floor === null)
        checks[`${unit.id}.floor`] = "price.floor_invalid";
      if (retail === null) continue;
      const read = { retail, jumla, floor };
      // Typed back to what the day would bring anyway: no row, as it would change nothing.
      if (before !== null && samePrices(read, before)) continue;
      rows.push({ unit: unit.id, ...read });
    }
    setOwn(checks);
    if (Object.keys(checks).length > 0) return;
    if (rows.length === 0) {
      setNothing(true);
      return;
    }
    // The same ids for a try of the same boxes; new ones once any of them changed.
    const sentNote = note.trim();
    const carried = JSON.stringify({ day, sentNote, rows });
    if (lastSend.current?.carried !== carried)
      lastSend.current = {
        carried,
        body: {
          effective_from: day,
          note: sentNote,
          prices: rows.map((row) => ({ ...row, price_id: newId() })),
        },
      };
    setSentUnits(lastSend.current.body.prices.map((row) => row.unit));
    save.mutate(lastSend.current.body);
  }

  // Where each mistake shows: beside its box, the Sheet's own first, then the server's, a kipimo's by its place in what
  // was last sent; the rest above the buttons.
  const byField = fieldMessages(save.error);
  const placeOf = (unitId: string) => sentUnits.indexOf(unitId);
  const saidFor = (unitId: string, name: (typeof PRICE_BOXES)[number]) => {
    const code = own[`${unitId}.${name}`];
    if (code !== undefined) return codeMessage(codes, code);
    const place = placeOf(unitId);
    return place < 0 ? undefined : byField[`prices.${place}.${name}`];
  };
  const saidOf = (name: "effective_from" | "note") => {
    const code = own[name];
    return code !== undefined ? codeMessage(codes, code) : byField[name];
  };
  const boxNames = [
    "effective_from",
    "note",
    ...sentUnits.flatMap((_, place) =>
      PRICE_BOXES.map((name) => `prices.${place}.${name}`),
    ),
  ];
  const above = aboutTheChange(save.error, boxNames);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("priceSheet.title", { name: product.name })}
      description={t("priceSheet.description")}
      // Hifadhi: it saves new prices, and takes nothing away.
      actionLabel={t("priceSheet.save")}
      onAction={send}
      // Held while it is sent, so a second tap sends nothing, and the Sheet stays until its answer comes.
      busy={save.isPending}
      // Offline, nothing is sent, so nothing waits unsent while it looks done.
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Field
        label={t("priceSheet.day")}
        hint={t("priceSheet.dayHint")}
        error={saidOf("effective_from")}
        type="date"
        // The phone's calendar offers nothing before the shop's today; the server refuses one anyway.
        min={today}
        value={day}
        onChange={(event) => changeDay(event.target.value)}
        // The person just asked for this Sheet: the keyboard starts in its first box.
        autoFocus
      />
      {units.map((unit) => {
        const boxes = typed[unit.id] as Boxes;
        return (
          // One group per kipimo, named by it, so a screen reader says whose boxes these are.
          <fieldset key={unit.id} className="grid gap-3">
            <legend className="mb-2 font-semibold">{unit.name}</legend>
            <Field
              label={t("form.unit.retail")}
              error={saidFor(unit.id, "retail")}
              value={boxes.retail}
              onChange={(event) =>
                change(unit.id, { retail: event.target.value })
              }
              // A number keypad: whole shillings, "65,000" or "65000" (typedAmount).
              inputMode="numeric"
              autoComplete="off"
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <Field
                label={t("form.unit.jumla")}
                hint={t("form.unit.jumlaHint")}
                error={saidFor(unit.id, "jumla")}
                value={boxes.jumla}
                onChange={(event) =>
                  change(unit.id, { jumla: event.target.value })
                }
                inputMode="numeric"
                autoComplete="off"
              />
              <Field
                label={t("form.unit.floor")}
                hint={t("form.unit.floorHint")}
                error={saidFor(unit.id, "floor")}
                value={boxes.floor}
                onChange={(event) =>
                  change(unit.id, { floor: event.target.value })
                }
                inputMode="numeric"
                autoComplete="off"
              />
            </div>
          </fieldset>
        );
      })}
      <Field
        label={t("priceSheet.note")}
        hint={t("priceSheet.noteHint")}
        error={saidOf("note")}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        autoComplete="off"
        // As the server keeps it (Price.note, 200 characters).
        maxLength={200}
      />
      {nothing ? (
        <Alert kind="info">
          <AlertDescription>{t("priceSheet.nothing")}</AlertDescription>
        </Alert>
      ) : null}
      {/* Who may; an id taken; a kipimo not the product's; no network. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
