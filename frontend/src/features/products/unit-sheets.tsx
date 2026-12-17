// unit-sheets.tsx — a product's vipimo, changed from its own page, each in a Sheet (CAT-11, Jack: A, 17 Dec 2026):
//
//   Vipimo na bei za leo                                 [Ongeza kipimo]
//     Mfuko 50 kg   TSh 35,000
//
//   Ongeza kipimo → Sheet: Kipimo kipya cha Pumba ya mahindi
//     Jina la kipimo  Kilo · kilo / kilo · Kimoja ni kg 1 · ☑ mzani · 700 · jumla · chini      [Ghairi] [Ongeza kipimo]
//   → "Kilo kimeongezwa kwenye Pumba ya mahindi." · the kilo under the bag, the bag still the counter's first pick
//
// The Sheet's boxes are one kipimo of Bidhaa mpya's (UnitFields, readUnit), checked the same way, so a kipimo is typed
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
// Only for someone the server says may (`may_add_unit`: product.manage and price.change on every side the product is
// sold on, which the screen can't tell alone), and only while the product is sold.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, answerOf, ApiRefusal } from "@/api/refusal";
import type { components } from "@/api/schema";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Sheet } from "@/components/design/sheet";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { newId } from "@/lib/ids";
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
import { keepProduct, type Product, PRODUCTS, type UnitCode } from "./products";

type AddedUnit = components["schemas"]["AddedUnitRequest"];

/** The codes that say the product changed since the page read it: the Sheet closes, and the page reads it again. */
const CHANGED_MEANWHILE = new Set(["product.archived"]);

/** The page's half of a product's vipimo: the button and the Sheet, each placed by the page; what happened goes on the
 * page's line (`news`). */
export function useUnitSheets(product: Product, news: NewsLine) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  // Whether the last close was a change, for the Sheet to give the keyboard to the line: read as the Sheet goes, which
  // is after the draw that took it away, so a ref, not the state (product-status.tsx).
  const afterChange = useRef(false);

  function said(sentence: string) {
    afterChange.current = true;
    setOpen(false);
    news.say(sentence);
  }

  function openSheet() {
    afterChange.current = false;
    news.clear();
    setOpen(true);
  }

  function cancelled() {
    setOpen(false);
    // Asked again: a send whose answer was lost may have added it, and the page would not show it.
    void store.invalidateQueries({ queryKey: PRODUCTS });
  }

  return {
    /** Ongeza kipimo, on Vipimo's heading row: only while it is sold, to someone who may. */
    addButton:
      product.status === "active" && product.may_add_unit ? (
        // Normal, on the heading's row, which a big one would crowd, as Badilisha on Taarifa zake.
        <Button ref={opener} kind="second" size="normal" onClick={openSheet}>
          {t("unitSheet.add.button")}
        </Button>
      ) : null,
    /** Mounted only while open, so a Sheet closed with Ghairi forgets what was typed (worker-actions.tsx). */
    sheet: open ? (
      <AddUnitSheet
        product={product}
        onDone={(changed, unitName) =>
          said(t("unitSheet.add.done", { unit: unitName, name: changed.name }))
        }
        onChangedMeanwhile={(code) => said(codeMessage(codes, code))}
        onCancel={cancelled}
        // After a change, the line; after Ghairi, the very button that opened it.
        finalFocus={() =>
          afterChange.current ? news.ref.current : opener.current
        }
      />
    ) : null,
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
