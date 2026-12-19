// change-product-form.tsx — Badilisha's boxes (CAT-9), on their own page (edit-product-screen.tsx): a product's own
// fields and its Lebo, already filled in from its page, top to bottom:
//
//   Jina                                   Pumba ya mahindi
//   Majina mengine wanayosema wateja       pumba, bran
//   Inahesabiwa kwa                        kg. Haibadiliki: vipimo vyake vinahesabiwa kwa kg.
//   Lebo                                   Mnyama: ☑ Ng'ombe ☐ Kuku …
//   ☐ Ina bechi na tarehe ya kuisha
//   ☐ Inauzwa kwa cheti cha daktari tu
//   [Hifadhi]
//
// The same boxes as Bidhaa mpya's top half (product-form.tsx), with its TagBoxes and its reading of the other names.
// No sides and no kipimo: those are CAT-11's, on the product's page. No barcodes: scanning is Later, and the server
// keeps them as they are. The base unit is a choice only while no kipimo and no buying price counts in it; once one
// does, which is every product Bidhaa mpya adds, it is said in words, as the server would refuse a change
// (product.base_unit_fixed): Pumba's bag would silently become 50 litres.
//
// One Hifadhi sends every field as it now reads, with the version of the product the form opened on (02 §1,
// apps/core/editing.py). If someone else changed it since, the server refuses it (409 version_conflict): the form is
// done, the product's page says so in one line and reads it again, so nobody's change is undone by an old copy. The
// same line is true when this very Hifadhi went through and its answer was lost, then was sent again (CAT-4's v1.248
// note): it says to look at the product as it is now. A product stopped meanwhile (product.archived) ends the form
// the same way, with the server's own sentence. The version and each box's start are kept from the moment the form
// opened, never a later read, as on a worker's Badilisha (worker-details-form.tsx).
//
// What the form can see is said at once, beside its box, and nothing is sent: an empty name. With every box as it
// started, nothing is sent either: the page says nothing changed. The server says the rest, beside its box where it
// has one: a taken or blank name beside Jina, a base unit kept beside Inahesabiwa kwa, a tag not found beside Lebo;
// and above Hifadhi what names no box: on the demo, the seed's products (demo.products_fixed), and who may.
//
// No id of the client's: a change makes nothing, and the version refuses a second one sent on the same copy.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, answerOf, ApiRefusal } from "@/api/refusal";
import type { components } from "@/api/schema";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Choice } from "@/components/design/choice";
import { Field } from "@/components/design/field";
import { Tick } from "@/components/design/ticks";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { UNIT_CODES, type UnitCode } from "@/lib/units";
import { useOnline } from "@/offline/network";

import { otherNamesOf, TagBoxes } from "./product-form";
import { keepProduct, type Product, PRODUCTS, type Tag } from "./products";

type ChangedProduct = components["schemas"]["ChangedProductRequest"];

/** The boxes that say their own mistake, by the names the server gives them; a list's (`tags.0`) beside its list. */
const BOXES = ["name", "other_names", "base_unit", "tags"] as const;

/** The codes that say the product changed since the form opened: an older copy, or a product stopped meanwhile. */
const CHANGED_MEANWHILE = new Set(["version_conflict", "product.archived"]);

/** What the form holds, as the person sees it: the other names as one line of text, the tags by id. */
type Boxes = {
  name: string;
  otherNames: string;
  baseUnit: UnitCode;
  tags: string[];
  batches: boolean;
  prescription: boolean;
};

/** What each box starts at: the product as its page shows it. */
function boxesOf(product: Product): Boxes {
  return {
    name: product.name,
    otherNames: product.other_names.join(", "),
    baseUnit: product.base_unit as UnitCode,
    tags: product.tags.map((tag) => tag.id),
    batches: product.tracks_batches,
    prescription: product.prescription_only,
  };
}

/** What the server would keep from the boxes: the words trimmed and split as it keeps them, the tags in one order. */
function sendable(boxes: Boxes): Omit<ChangedProduct, "version"> {
  return {
    name: boxes.name.trim(),
    other_names: otherNamesOf(boxes.otherNames),
    base_unit: boxes.baseUnit,
    tags: [...boxes.tags].sort(),
    tracks_batches: boxes.batches,
    prescription_only: boxes.prescription,
  };
}

export function ChangeProductForm({
  product,
  tags,
  onDone,
  onNothingChanged,
  onChangedMeanwhile,
}: {
  product: Product;
  /** The shop's tags, by group then A to Z, as the server sends them. */
  tags: Tag[];
  /** Saved: the product as the server keeps it now. */
  onDone: (product: Product) => void;
  /** Hifadhi with every box as it started. */
  onNothingChanged: () => void;
  /** Someone else changed or stopped the product first: what to say. */
  onChangedMeanwhile: (sentence: string) => void;
}) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();

  // The product as the form opened on it, kept: what "changed" means, and the version sent back (see the top).
  const [start] = useState(() => ({
    boxes: boxesOf(product),
    version: product.version,
  }));
  const [boxes, setBoxes] = useState(start.boxes);
  const [ownName, setOwnName] = useState<string | null>(null);

  const change = useMutation({
    mutationFn: (body: ChangedProduct) =>
      answerOf(
        api.PATCH("/api/v1/catalog/products/{id}/", {
          params: { path: { id: product.id } },
          body,
        }),
      ),
    onSuccess: (changed) => {
      keepProduct(store, changed);
      onDone(changed);
    },
    onError: (error) => {
      // The product changed since the form opened: someone else got there first, or this very change went through
      // and its answer was lost, then was sent again. Read it again, its page and the lists, so the page shows it as
      // it is now; the line says what happened in words true of both.
      if (
        error instanceof ApiRefusal &&
        CHANGED_MEANWHILE.has(error.body.code)
      ) {
        void store.invalidateQueries({ queryKey: PRODUCTS });
        onChangedMeanwhile(
          error.body.code === "version_conflict"
            ? t("edit.changedMeanwhile", { name: product.name })
            : codeMessage(codes, error.body.code),
        );
      }
    },
  });

  function set<K extends keyof Boxes>(box: K, value: Boxes[K]) {
    setBoxes((typed) => ({ ...typed, [box]: value }));
  }

  function send(event: FormEvent) {
    // The browser would send the form itself and load a new page; the app sends it instead.
    event.preventDefault();
    // The last send's refusal is about what was sent then: each tap shows only what it finds.
    change.reset();
    const now = sendable(boxes);
    if (JSON.stringify(now) === JSON.stringify(sendable(start.boxes))) {
      onNothingChanged();
      return;
    }
    if (now.name === "") {
      setOwnName("product.name_blank");
      return;
    }
    setOwnName(null);
    change.mutate({ version: start.version, ...now });
  }

  // Where each refusal shows: beside its box, the form's own first, then the server's; a list's beside its list.
  // Everything else above Hifadhi; a change meanwhile ends the form, its line on the product's page.
  const byField = fieldMessages(change.error);
  const said = (field: string): string | undefined =>
    byField[field] ??
    Object.entries(byField).find(([name]) => name.startsWith(`${field}.`))?.[1];
  const code =
    change.error instanceof ApiRefusal ? change.error.body.code : undefined;
  const fields =
    change.error instanceof ApiRefusal
      ? Object.keys(change.error.body.fields)
      : [];
  const above =
    code !== undefined && CHANGED_MEANWHILE.has(code)
      ? null
      : aboutTheChange(
          change.error,
          fields.filter((field) =>
            (BOXES as readonly string[]).includes(field.split(".")[0] ?? ""),
          ),
        );

  return (
    // noValidate: the browser's own checks would speak its language, not the shop's.
    <form noValidate onSubmit={send} className="grid gap-6">
      <Field
        label={t("form.name")}
        hint={t("form.nameHint")}
        error={ownName !== null ? codeMessage(codes, ownName) : said("name")}
        value={boxes.name}
        onChange={(event) => set("name", event.target.value)}
        autoComplete="off"
        // As the server keeps it (Product.name, 100 characters).
        maxLength={100}
      />
      <Field
        label={t("form.otherNames")}
        hint={t("form.otherNamesHint")}
        error={said("other_names")}
        value={boxes.otherNames}
        onChange={(event) => set("otherNames", event.target.value)}
        autoComplete="off"
      />
      {product.base_unit_fixed ? (
        // Kept, so said in words, as a box the server would refuse is no choice (product.base_unit_fixed).
        <div className="grid gap-1">
          <p className="text-base leading-snug font-semibold">
            {t("form.baseUnit")}
          </p>
          <p>{t(`units.${start.boxes.baseUnit}`)}</p>
          <p className="text-muted-foreground">
            {t("edit.baseUnitFixed", {
              unit: t(`units.${start.boxes.baseUnit}`),
            })}
          </p>
        </div>
      ) : (
        <Choice
          label={t("form.baseUnit")}
          hint={t("form.baseUnitHint")}
          error={said("base_unit")}
          options={UNIT_CODES.map((unit) => ({
            value: unit,
            label: t(`units.${unit}`),
          }))}
          value={boxes.baseUnit}
          onValueChange={(unit) => set("baseUnit", unit as UnitCode)}
        />
      )}
      <TagBoxes
        tags={tags}
        value={boxes.tags}
        onValueChange={(ticked) => set("tags", ticked)}
        error={said("tags")}
      />
      <div className="grid gap-2">
        <Tick
          label={t("form.batches")}
          checked={boxes.batches}
          onCheckedChange={(checked) => set("batches", checked)}
        />
        <Tick
          label={t("form.prescription")}
          checked={boxes.prescription}
          onCheckedChange={(checked) => set("prescription", checked)}
        />
      </div>
      <ApiErrorAlert error={above} />
      <div className="flex flex-wrap gap-3">
        {/* Switched off while it is sent, so a second tap sends nothing, and while offline, so nothing waits unsent
            while it looks done (worker-form.tsx). */}
        <Button type="submit" disabled={change.isPending || !online}>
          {t("form.save")}
        </Button>
      </div>
    </form>
  );
}
