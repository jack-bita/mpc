// unit-sheets.tsx — a product's vipimo, changed from its own page, each in a Sheet (CAT-11, Jack: A, 17 Dec 2026):
//
//   Vipimo na bei za leo                                 [Ongeza kipimo]
//     Mfuko 50 kg   TSh 35,000
//
//   Ongeza kipimo → Sheet: Kipimo kipya cha Pumba ya mahindi
//     Jina la kipimo  Kilo · kilo / kilo · Kimoja ni kg 1 · ☑ mzani · 700 · jumla · chini      [Ghairi] [Ongeza kipimo]
//   → "Kipimo Kilo kimeongezwa kwenye Pumba ya mahindi." · the kilo under the bag, the bag still the counter's first pick
//
//   Kilo · [Badilisha] → Sheet: Badilisha Kilo
//     Jina la kipimo · kilo / kilo · ☑ mzani · Kimoja ni kg 1 (words, never a box)
//     [Fanya cha kwanza] [Acha kipimo hiki]                                                    [Ghairi] [Hifadhi]
//   A stopped one, under Vilivyoachwa · [Badilisha] → the same Sheet, its main button Rudisha
//
// A kipimo's size is shown and never changed: a wrong size is a new kipimo (P1). Its Badilisha sends every box as it
// now reads and the version the page read it at, a stale one refused (version_conflict). Fanya cha kwanza makes it the
// counter's first pick (make_default_unit), by the same version, held with "Hifadhi kwanza…" while a box differs from
// what the Sheet opened on, so a new name never closes the Sheet unsaved. Acha kipimo hiki stops it, red, as it leaves every
// counter; never the first pick (selling_unit.default_archived): the Sheet says to make another first, and has no such
// button. No reason is asked (Jack, CAT-1's review: B): the edit history keeps who and when.
//
// Ongeza kipimo's boxes are one kipimo of Bidhaa mpya's (UnitFields, readUnit), checked the same way, so a kipimo is typed
// the same wherever it is typed. One Hifadhi saves the kipimo and its price from the shop's today, or neither
// (add_unit_with_price): a kipimo with no price would reach the counters with nothing to sell it by.
//
// The ids are made on the phone (ADR-0007), the kipimo's and its price's, and sent again with every try of the same
// boxes: a send whose answer the network lost, tried again, gets the stored kipimo back, never a second kilo. A changed
// box gets new ids, as the server answers a repeated id with what it stored, whatever the new send carries.
//
// The answer is the product as it is now, put in the store (keepProduct), so the page shows the kilo at once; what
// happened goes on the page's one line (news-line.tsx). Stopped meanwhile (product.archived), the Sheet closes and the
// line says so; the server's other words show beside their boxes, or above the Sheet's buttons: on the demo, the seed's
// products (demo.products_fixed), who may, an id taken, no network.
//
// Only for someone the server says may, which the screen can't tell alone, and only while the product is sold:
// Ongeza kipimo asks `may_add_unit` (product.manage and price.change on every side the product is sold on), a kipimo's
// Badilisha `may_change` (product.manage on every side).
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
import { Alert, AlertDescription } from "@/components/design/alert";
import { Button } from "@/components/design/button";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { Tick } from "@/components/design/ticks";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { Decimal } from "@/lib/decimal";
import { formatQuantity } from "@/lib/format";
import { newId } from "@/lib/ids";
import type { UnitCode } from "@/lib/units";
import { useOnline } from "@/offline/network";

import type { NewsLine } from "./news-line";
import {
  type Checks,
  emptyUnit,
  readUnit,
  UNIT_BOXES,
  type UnitDraft,
  UnitFields,
} from "./product-form";
import { keepProduct, type Product, PRODUCTS } from "./products";

type AddedUnit = components["schemas"]["AddedUnitRequest"];
type ChangedUnit = components["schemas"]["ChangedUnitRequest"];
/** One kipimo as the product's page shows it: its version, words, size and today's prices. */
export type Unit = Product["units"][number];

/** The codes that say the product or the kipimo changed since the page read it: the Sheet closes, and the page reads
 * it again. */
const CHANGED_MEANWHILE = new Set([
  "version_conflict",
  "product.archived",
  "selling_unit.archived",
]);

/** Which Sheet is open: Ongeza kipimo, or a kipimo's Badilisha, by its id. */
type Open = { kind: "add" } | { kind: "change"; unitId: string } | null;

/** The page's half of a product's vipimo: the button and the Sheet, each placed by the page; what happened goes on the
 * page's line (`news`). */
export function useUnitSheets(product: Product, news: NewsLine) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  const [open, setOpen] = useState<Open>(null);
  // The button that opened the Sheet, for the keyboard to come back to after Ghairi: one of many Badilisha.
  const opener = useRef<HTMLButtonElement | null>(null);
  // Whether the last close was a change, for the Sheet to give the keyboard to the line: read as the Sheet goes, which
  // is after the draw that took it away, so a ref, not the state (product-status.tsx).
  const afterChange = useRef(false);

  function said(sentence: string) {
    afterChange.current = true;
    setOpen(null);
    news.say(sentence);
  }

  function openSheet(which: Open, event: MouseEvent<HTMLButtonElement>) {
    opener.current = event.currentTarget;
    afterChange.current = false;
    news.clear();
    setOpen(which);
  }

  function cancelled() {
    setOpen(null);
    // Asked again: a send whose answer was lost may have added it, and the page would not show it.
    void store.invalidateQueries({ queryKey: PRODUCTS });
  }

  return {
    /** Ongeza kipimo, on Vipimo's heading row: only while it is sold, to someone who may. */
    addButton:
      product.status === "active" && product.may_add_unit ? (
        // Normal, on the heading's row, which a big one would crowd, as Badilisha on Taarifa zake.
        <Button
          kind="second"
          size="normal"
          onClick={(event) => openSheet({ kind: "add" }, event)}
        >
          {t("unitSheet.add.button")}
        </Button>
      ) : null,
    /** A kipimo's Badilisha, on its row: only while the product is sold, to someone who may. Named with the kipimo,
     * "Badilisha Kilo", as each row has one. */
    changeButton: (unit: Unit) =>
      product.status === "active" && product.may_change ? (
        <Button
          kind="second"
          size="normal"
          aria-label={t("unitSheet.change.buttonFor", { unit: unit.name })}
          onClick={(event) =>
            openSheet({ kind: "change", unitId: unit.id }, event)
          }
        >
          {t("change")}
        </Button>
      ) : null,
    /** Mounted only while open, so a Sheet closed with Ghairi forgets what was typed (worker-actions.tsx). */
    sheet:
      open === null ? null : open.kind === "change" ? (
        <ChangeUnitSheet
          product={product}
          unitId={open.unitId}
          onDone={said}
          onChangedMeanwhile={(code) => said(codeMessage(codes, code))}
          onCancel={cancelled}
          finalFocus={() =>
            afterChange.current ? news.ref.current : opener.current
          }
        />
      ) : (
        <AddUnitSheet
          product={product}
          onDone={(changed, unitName) =>
            said(
              t("unitSheet.add.done", { unit: unitName, name: changed.name }),
            )
          }
          onChangedMeanwhile={(code) => said(codeMessage(codes, code))}
          onCancel={cancelled}
          // After a change, the line; after Ghairi, the very button that opened it.
          finalFocus={() =>
            afterChange.current ? news.ref.current : opener.current
          }
        />
      ),
  };
}

/** Ongeza kipimo: one kipimo's boxes and its prices from today, in a Sheet over the product's page. */
function AddUnitSheet({
  product,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  product: Product;
  /** Done: the product as the server answered, and the new kipimo's name. */
  onDone: (product: Product, unitName: string) => void;
  /** The product changed since the page read it: the server's code. */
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
  const [unit, setUnit] = useState<UnitDraft>(emptyUnit);
  const [own, setOwn] = useState<Checks>({});
  // The last send: what it carried, and its ids, so a try of the same boxes sends the same ids (see the top).
  const lastSend = useRef<{ carried: string; body: AddedUnit } | null>(null);

  const save = useMutation({
    mutationFn: (body: AddedUnit) =>
      answerOf(api.POST("/api/v1/catalog/units/", { body })),
    onSuccess: (changed, body) => {
      // The product as it is now, on its page at once; Bidhaa asked again, never the page's own read, which could
      // bring an older answer back over this one (keepProduct).
      keepProduct(store, changed);
      onDone(changed, body.name);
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

  /** The Sheet's main button. */
  function send() {
    // The last send's refusal is about what was sent then: each tap shows only what it finds.
    save.reset();
    const checks: Checks = {};
    // One kipimo: each box under its own name, as the server names them for this route (`factor`).
    const sent = readUnit(unit, (box) => box, checks);
    setOwn(checks);
    if (Object.keys(checks).length > 0) return;
    // The same ids for a try of the same boxes; new ones once any of them changed.
    const carried = JSON.stringify(sent);
    if (lastSend.current?.carried !== carried)
      lastSend.current = {
        carried,
        body: { ...sent, product: product.id, id: newId(), price_id: newId() },
      };
    save.mutate(lastSend.current.body);
  }

  // Where each mistake shows: beside its box, the Sheet's own first, then the server's; the rest above the buttons.
  const byField = fieldMessages(save.error);
  const said = (box: (typeof UNIT_BOXES)[number]): string | undefined => {
    const code = own[box];
    return code !== undefined ? codeMessage(codes, code) : byField[box];
  };
  const above = aboutTheChange(save.error, UNIT_BOXES);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("unitSheet.add.title", { name: product.name })}
      description={t("unitSheet.add.description")}
      // Names the action, as the last tap should say what it does (UI-10).
      actionLabel={t("unitSheet.add.button")}
      onAction={send}
      // Held while it is sent, so a second tap sends nothing, and the Sheet stays until its answer comes.
      busy={save.isPending}
      // Offline, nothing is sent, so nothing waits unsent while it looks done.
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <UnitFields
        unit={unit}
        baseUnit={product.base_unit as UnitCode}
        said={said}
        onChange={(part) => setUnit((typed) => ({ ...typed, ...part }))}
        // The person just asked for this Sheet: the keyboard starts in its first box.
        focusFirst
      />
      {/* On the demo, the seed's products; who may; an id taken; the scale's tick; no network. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}

/** A kipimo's Badilisha: its words and the scale's tick, its size as words; Fanya cha kwanza and Acha kipimo hiki; or,
 * stopped, Rudisha. */
function ChangeUnitSheet({
  product,
  unitId,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: {
  product: Product;
  /** The kipimo, by id: found among the active and the stopped ones of the page's product. */
  unitId: string;
  /** Done: the line to say. */
  onDone: (sentence: string) => void;
  /** The product or the kipimo changed since the page read it: the server's code. */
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
  // The kipimo as the page read it, kept for the Sheet's life: a new read of the page meanwhile changes nothing here,
  // as the Sheet sends the version it opened on.
  const [unit] = useState(() =>
    [...product.units, ...product.stopped_units].find(
      (one) => one.id === unitId,
    ),
  );
  // Stopped or not, as the page read it when the Sheet opened, as `unit` is: a new read of the page meanwhile, after
  // another person's Acha, would turn Hifadhi into Rudisha under a person's fingers (CAT-11's review). The server then
  // answers the version the Sheet opened on (version_conflict).
  const [stopped] = useState(() =>
    product.stopped_units.some((one) => one.id === unitId),
  );
  const [name, setName] = useState(unit?.name ?? "");
  const [wordOne, setWordOne] = useState(unit?.word_one ?? "");
  const [wordMany, setWordMany] = useState(unit?.word_many ?? "");
  const [weighed, setWeighed] = useState(unit?.is_weighed ?? false);
  const [own, setOwn] = useState<Checks>({});
  const saveFirstId = useId();

  /** What happened, for the line: saved, made first, stopped, or brought back. */
  type Done = "saved" | "first" | "stopped" | "back";
  const change = useMutation({
    mutationFn: ({ act, body }: { act: Done; body: ChangedUnit }) => {
      const path = { params: { path: { id: unitId } } };
      return answerOf(
        act === "first"
          ? api.POST("/api/v1/catalog/units/{id}/make-default/", {
              ...path,
              body: { version: body.version },
            })
          : api.PATCH("/api/v1/catalog/units/{id}/", { ...path, body }),
      );
    },
    onSuccess: (changed, { act, body }) => {
      // The product as it is now, on its page at once (keepProduct).
      keepProduct(store, changed);
      onDone(t(`unitSheet.change.${act}`, { unit: body.name }));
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

  if (unit === undefined) return null;
  // Read once the kipimo is found, so `unit` is known from here on.
  const opened = unit;
  // A box typed into: Fanya cha kwanza sends only the version, so it waits until Hifadhi has kept what was typed, or
  // the new name would close the Sheet unsaved under "Kipimo Kilo sasa ndicho…" (CAT-11's review).
  const typedInto =
    name !== opened.name ||
    wordOne !== opened.word_one ||
    wordMany !== opened.word_many ||
    weighed !== opened.is_weighed;

  /** Each of the Sheet's buttons: every box as it now reads, with the status the button names. */
  function send(act: Done) {
    // The last send's refusal is about what was sent then: each tap shows only what it finds.
    change.reset();
    const checks: Checks = {};
    const body: ChangedUnit = {
      version: opened.version,
      name: name.trim(),
      word_one: wordOne.trim(),
      word_many: wordMany.trim(),
      is_weighed: weighed,
      // Acha kipimo hiki stops it; every other button keeps it sold, Rudisha bringing a stopped one back.
      status: act === "stopped" ? "archived" : "active",
    };
    if (body.name === "") checks.name = "selling_unit.name_blank";
    if (body.word_one === "") checks.word_one = "selling_unit.word_blank";
    if (body.word_many === "") checks.word_many = "selling_unit.word_blank";
    setOwn(checks);
    // Fanya cha kwanza sends no box, only the version: it is held while a box differs from what the Sheet opened on.
    if (act !== "first" && Object.keys(checks).length > 0) return;
    change.mutate({
      act,
      body: act === "first" ? { ...body, name: opened.name } : body,
    });
  }

  const byField = fieldMessages(change.error);
  const said = (box: "name" | "word_one" | "word_many" | "status") => {
    const code = own[box];
    return code !== undefined ? codeMessage(codes, code) : byField[box];
  };
  // The first pick stopped (selling_unit.default_archived) is said under the Sheet's buttons, as its own line.
  const above = aboutTheChange(change.error, [
    "name",
    "word_one",
    "word_many",
    "status",
  ]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("unitSheet.change.title", { unit: opened.name })}
      description={
        stopped
          ? t("unitSheet.change.stoppedDescription")
          : t("unitSheet.change.description")
      }
      // Rudisha for a stopped one; Hifadhi for the rest.
      actionLabel={stopped ? t("unitSheet.change.backButton") : t("form.save")}
      onAction={() => send(stopped ? "back" : "saved")}
      busy={change.isPending}
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Field
        label={t("form.unit.name")}
        error={said("name")}
        value={name}
        onChange={(event) => setName(event.target.value)}
        autoComplete="off"
        // As the server keeps it (SellingUnit.name, 40 characters).
        maxLength={40}
        autoFocus
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t("form.unit.wordOne")}
          error={said("word_one")}
          value={wordOne}
          onChange={(event) => setWordOne(event.target.value)}
          autoComplete="off"
          maxLength={20}
        />
        <Field
          label={t("form.unit.wordMany")}
          error={said("word_many")}
          value={wordMany}
          onChange={(event) => setWordMany(event.target.value)}
          autoComplete="off"
          maxLength={20}
        />
      </div>
      <Tick
        label={t("form.unit.weighed")}
        checked={weighed}
        onCheckedChange={setWeighed}
      />
      {/* The size as words: a wrong size is a new kipimo (P1). */}
      <p className="font-semibold">
        {t("unitSheet.change.size", {
          unit: t(`units.${product.base_unit as UnitCode}`),
          size: formatQuantity(new Decimal(opened.factor)),
        })}
      </p>
      <p className="text-muted-foreground">{t("unitSheet.change.sizeFixed")}</p>
      {stopped ? null : opened.is_default ? (
        // The first pick: nothing to move, and never stopped.
        <p className="text-muted-foreground">{t("unitSheet.change.isFirst")}</p>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button
            kind="second"
            onClick={() => send("first")}
            disabled={change.isPending || !online || typedInto}
            aria-describedby={typedInto ? saveFirstId : undefined}
          >
            {t("unitSheet.change.firstButton")}
          </Button>
          {/* Red: it leaves every counter. */}
          <Button
            kind="danger"
            onClick={() => send("stopped")}
            disabled={change.isPending || !online}
          >
            {t("unitSheet.change.stopButton")}
          </Button>
        </div>
      )}
      {typedInto && !stopped && !opened.is_default ? (
        <p id={saveFirstId} className="text-muted-foreground">
          {t("unitSheet.change.saveFirst")}
        </p>
      ) : null}
      {said("status") ? (
        <Alert kind="danger">
          <AlertDescription>{said("status")}</AlertDescription>
        </Alert>
      ) : null}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
