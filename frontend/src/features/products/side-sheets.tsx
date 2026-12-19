// side-sheets.tsx — a product's sides, changed from its own page, each in a Sheet (CAT-11, Jack: A, 17 Dec 2026):
//
//   Pande                                                  [Weka upande]
//     Vyakula   Rafu 2 · Agiza ikifika kg 5                [Badilisha]
//     Dawa      Haiuzwi hapa                               [Badilisha]
//
//   Weka upande → Sheet: Upande ● Dawa · Rafu [Rafu 4] · Agiza ikifika kg [3]               [Ghairi] [Weka upande]
//   → "Pumba ya mahindi sasa inauzwa upande wa Dawa." · the Dawa row on the page
//   A side's Badilisha → Sheet: Rafu · Agiza ikifika · [Ondoa upande huu]                    [Ghairi] [Hifadhi]
//   Switched off, its main button is Rudisha upande huu.
//
// Each side's row is that side's business (Jack, CAT-1: B): putting a product on a side and changing its row ask
// product.manage on that side alone, so an Order writer on Vyakula fixes the lick's Vyakula shelf though Dawa sells it
// too. The server says which rows the person may change (`may_change` on each) and which sides they may put it on
// (`sides_to_put_on`): the screen sees only the person's own sides, and can't tell alone.
//
// Ondoa upande huu switches the side off: nothing is deleted (rule 7), the row stays, as "Haiuzwi hapa", and its Sheet
// switches it on again. The last side stays on (product.last_side), said under the Sheet's buttons in words that point
// to Acha kuuza. The reorder level is in the product's base unit, 0 allowed ("when it runs out"), read with big.js
// (typedLevel, rule 3); the amount to buy then isn't in the Sheet, and goes back as the page gave it.
//
// Weka upande's row id is made on the phone (ADR-0007), and sent again with every try of the same boxes. Each answer is
// the product as it is now, put in the store (keepProduct); what happened goes on the page's one line (news-line.tsx).
// Changed meanwhile (version_conflict) or stopped (product.archived), the Sheet closes and the line says so.
//
// Ondoa on the last side the person sees, another side still selling it (Jack, CAT-11's review: B): an Order writer on
// Vyakula alone takes the lick off Vyakula, as that row is Vyakula's business; the lick is then on Dawa alone, which
// they don't see, so its page is no longer theirs. The answer says so, as none of their rows is sold here any more:
// the Sheet takes them to Bidhaa, in the page's place, with the line, never a Rudisha the server would refuse.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { type MouseEvent, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, answerOf, ApiRefusal } from "@/api/refusal";
import type { components } from "@/api/schema";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Alert, AlertDescription } from "@/components/design/alert";
import { Button } from "@/components/design/button";
import { Choice } from "@/components/design/choice";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { Decimal } from "@/lib/decimal";
import { newId } from "@/lib/ids";
import { typedLevel } from "@/lib/typed-size";
import type { UnitCode } from "@/lib/units";
import { useOnline } from "@/offline/network";

import type { NewsLine } from "./news-line";
import { leaveNews } from "./page-news";
import { keepProduct, type Product, PRODUCTS, PRODUCTS_PAGE } from "./products";

type NewRow = components["schemas"]["NewProductSideRequest"];
type ChangedRow = components["schemas"]["ChangedProductSideRequest"];
/** The product's row on one side, as its page shows it. */
export type SideRow = Product["side_rows"][number];

/** The codes that say the product or the row changed since the page read it: the Sheet closes, and the page reads it
 * again. */
const CHANGED_MEANWHILE = new Set(["version_conflict", "product.archived"]);

/** Which Sheet is open: Weka upande, or a side's Badilisha, by its row's id. */
type Open = { kind: "put" } | { kind: "change"; rowId: string } | null;

/** The Sheet's two boxes, as typed, read into what is sent; a level that isn't a number put in `checks`. */
function readBoxes(
  shelf: string,
  level: string,
  checks: Record<string, string>,
): { shelf_label: string; reorder_level: string | null } {
  const typed = level.trim();
  const reorder = typed === "" ? null : typedLevel(typed);
  if (typed !== "" && reorder === null)
    checks.reorder_level = "product_side.reorder_level_invalid";
  return { shelf_label: shelf.trim(), reorder_level: reorder };
}

/** The page's half of a product's sides: the buttons and the Sheet, each placed by the page; what happened goes on the
 * page's line (`news`). */
export function useSideSheets(product: Product, news: NewsLine) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  const [open, setOpen] = useState<Open>(null);
  // The button that opened the Sheet, for the keyboard to come back to after Ghairi.
  const opener = useRef<HTMLButtonElement | null>(null);
  // Whether the last close was a change, read as the Sheet goes (product-status.tsx).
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
    // Asked again: a send whose answer was lost may have changed it, and the page would not show it.
    void store.invalidateQueries({ queryKey: PRODUCTS });
  }

  const sold = product.status === "active";
  const common = {
    product,
    onChangedMeanwhile: (code: string) => said(codeMessage(codes, code)),
    onCancel: cancelled,
    // After a change, the line; after Ghairi, the very button that opened it.
    finalFocus: () => (afterChange.current ? news.ref.current : opener.current),
  };

  return {
    /** Weka upande, on Pande's heading row: while it is sold, and only with a side to offer. */
    putButton:
      sold && product.sides_to_put_on.length > 0 ? (
        <Button
          kind="second"
          size="normal"
          onClick={(event) => openSheet({ kind: "put" }, event)}
        >
          {t("sideSheet.put.button")}
        </Button>
      ) : null,
    /** A side's Badilisha, on its row: while it is sold, to someone who holds the key on that side. Named with the
     * side, "Badilisha Vyakula", as each row has one. */
    changeButton: (row: SideRow) =>
      sold && row.may_change ? (
        <Button
          kind="second"
          size="normal"
          aria-label={t("sideSheet.change.buttonFor", { side: row.side_name })}
          onClick={(event) =>
            openSheet({ kind: "change", rowId: row.id }, event)
          }
        >
          {t("change")}
        </Button>
      ) : null,
    /** Mounted only while open, so a Sheet closed with Ghairi forgets what was typed (worker-actions.tsx). */
    sheet:
      open === null ? null : open.kind === "put" ? (
        <PutOnSideSheet {...common} onDone={said} />
      ) : (
        <ChangeSideSheet {...common} rowId={open.rowId} onDone={said} />
      ),
  };
}

type SheetProps = {
  product: Product;
  /** Done: the line to say. */
  onDone: (sentence: string) => void;
  /** The product or the row changed since the page read it: the server's code. */
  onChangedMeanwhile: (code: string) => void;
  /** Ghairi or Esc. */
  onCancel: () => void;
  /** Where the keyboard goes as the Sheet goes (sheet.tsx). */
  finalFocus: () => HTMLElement | null;
};

/** The level's box label, in the product's base unit: "Agiza ikifika (kg)". */
function useLevelLabel(product: Product): string {
  const t = useTranslations("products");
  return t("sideSheet.level", {
    unit: t(`units.${product.base_unit as UnitCode}`),
  });
}

/** Weka upande: a side to put the product on, its shelf and when to buy more. */
function PutOnSideSheet({
  product,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: SheetProps) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();
  const levelLabel = useLevelLabel(product);
  const offered = product.sides_to_put_on;
  // A choice of one is no choice: the one side, picked already.
  const [side, setSide] = useState<string | null>(
    offered.length === 1 ? (offered[0]?.id ?? null) : null,
  );
  const [shelf, setShelf] = useState("");
  const [level, setLevel] = useState("");
  const [own, setOwn] = useState<Record<string, string>>({});
  const lastSend = useRef<{ carried: string; body: NewRow } | null>(null);

  const save = useMutation({
    mutationFn: (body: NewRow) =>
      answerOf(api.POST("/api/v1/catalog/product-sides/", { body })),
    onSuccess: (changed, body) => {
      keepProduct(store, changed);
      const name = offered.find((one) => one.id === body.side)?.name ?? "";
      onDone(t("sideSheet.put.done", { name: changed.name, side: name }));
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

  function send() {
    save.reset();
    const checks: Record<string, string> = {};
    if (side === null) checks.side = "required";
    const boxes = readBoxes(shelf, level, checks);
    setOwn(checks);
    if (Object.keys(checks).length > 0 || side === null) return;
    const what = { product: product.id, side, ...boxes };
    // The same id for a try of the same boxes; a new one once any of them changed.
    const carried = JSON.stringify(what);
    if (lastSend.current?.carried !== carried)
      lastSend.current = { carried, body: { ...what, id: newId() } };
    save.mutate(lastSend.current.body);
  }

  const byField = fieldMessages(save.error);
  const said = (box: string) =>
    own[box] !== undefined ? codeMessage(codes, own[box]) : byField[box];
  const above = aboutTheChange(save.error, [
    "side",
    "shelf_label",
    "reorder_level",
  ]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("sideSheet.put.title", { name: product.name })}
      description={t("sideSheet.put.description")}
      actionLabel={t("sideSheet.put.button")}
      onAction={send}
      busy={save.isPending}
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Choice
        label={t("sideSheet.side")}
        error={said("side")}
        options={offered.map((one) => ({ value: one.id, label: one.name }))}
        value={side}
        onValueChange={setSide}
      />
      <Field
        label={t("sideSheet.shelf")}
        hint={t("sideSheet.shelfHint")}
        error={said("shelf_label")}
        value={shelf}
        onChange={(event) => setShelf(event.target.value)}
        autoComplete="off"
        // As the server keeps it (ProductSide.shelf_label, 20 characters).
        maxLength={20}
      />
      <Field
        label={levelLabel}
        hint={t("sideSheet.levelHint")}
        error={said("reorder_level")}
        value={level}
        onChange={(event) => setLevel(event.target.value)}
        // A keypad with a point, for 2.5.
        inputMode="decimal"
        autoComplete="off"
      />
      {/* On the demo, the seed's products; who may; on that side already; an id taken; no network. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}

/** A side's Badilisha: its shelf and when to buy more; Ondoa upande huu; or, switched off, Rudisha upande huu. */
function ChangeSideSheet({
  product,
  rowId,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: SheetProps & { rowId: string }) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();
  const router = useRouter();
  const levelLabel = useLevelLabel(product);
  // The row as the page read it, kept for the Sheet's life: it sends the version it opened on.
  const [row] = useState(() =>
    product.side_rows.find((one) => one.id === rowId),
  );
  const [shelf, setShelf] = useState(row?.shelf_label ?? "");
  // "5.000" as kept, shown as a person types it, "5", read with big.js (rule 3).
  const [level, setLevel] = useState(() =>
    row?.reorder_level == null ? "" : new Decimal(row.reorder_level).toString(),
  );
  const [own, setOwn] = useState<Record<string, string>>({});

  /** What happened, for the line: saved, switched off, or switched on again. */
  type Done = "saved" | "off" | "on";
  const change = useMutation({
    mutationFn: ({ body }: { act: Done; body: ChangedRow }) =>
      answerOf(
        api.PATCH("/api/v1/catalog/product-sides/{id}/", {
          params: { path: { id: rowId } },
          body,
        }),
      ),
    onSuccess: (changed, { act }) => {
      keepProduct(store, changed);
      const sentence = t(`sideSheet.change.${act}`, {
        name: changed.name,
        side: row?.side_name ?? "",
      });
      // Sold on none of the sides the person sees: its page is no longer theirs, so Bidhaa, in its place.
      if (!changed.side_rows.some((one) => one.sold_here)) {
        leaveNews({ product: null, sentence });
        router.replace(PRODUCTS_PAGE);
        return;
      }
      onDone(sentence);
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

  if (row === undefined) return null;
  const opened = row;
  const off = !opened.sold_here;

  /** Each of the Sheet's buttons: both boxes as they now read, with the switch the button names. */
  function send(act: Done) {
    change.reset();
    const checks: Record<string, string> = {};
    const boxes = readBoxes(shelf, level, checks);
    setOwn(checks);
    if (Object.keys(checks).length > 0) return;
    change.mutate({
      act,
      body: {
        version: opened.version,
        // Ondoa switches it off, Rudisha on; Hifadhi keeps it as it is.
        sold_here:
          act === "off" ? false : act === "on" ? true : opened.sold_here,
        ...boxes,
        // Not in the Sheet: back as the page gave it.
        reorder_qty: opened.reorder_qty,
      },
    });
  }

  const byField = fieldMessages(change.error);
  const said = (box: string) =>
    own[box] !== undefined ? codeMessage(codes, own[box]) : byField[box];
  const above = aboutTheChange(change.error, [
    "shelf_label",
    "reorder_level",
    "sold_here",
  ]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("sideSheet.change.title", {
        name: product.name,
        side: opened.side_name,
      })}
      description={
        off
          ? t("sideSheet.change.offDescription")
          : t("sideSheet.change.description")
      }
      // Rudisha upande huu for a side switched off; Hifadhi for the rest.
      actionLabel={off ? t("sideSheet.change.onButton") : t("form.save")}
      onAction={() => send(off ? "on" : "saved")}
      busy={change.isPending}
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Field
        label={t("sideSheet.shelf")}
        hint={t("sideSheet.shelfHint")}
        error={said("shelf_label")}
        value={shelf}
        onChange={(event) => setShelf(event.target.value)}
        autoComplete="off"
        maxLength={20}
        autoFocus
      />
      <Field
        label={levelLabel}
        hint={t("sideSheet.levelHint")}
        error={said("reorder_level")}
        value={level}
        onChange={(event) => setLevel(event.target.value)}
        inputMode="decimal"
        autoComplete="off"
      />
      {off ? null : (
        <div>
          {/* Red: the side's counter stops selling it. */}
          <Button
            kind="danger"
            onClick={() => send("off")}
            disabled={change.isPending || !online}
          >
            {t("sideSheet.change.offButton")}
          </Button>
        </div>
      )}
      {/* The last side, which stays on: in words that point to Acha kuuza. */}
      {said("sold_here") ? (
        <Alert kind="danger">
          <AlertDescription>{said("sold_here")}</AlertDescription>
        </Alert>
      ) : null}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
