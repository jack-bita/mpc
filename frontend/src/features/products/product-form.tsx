// product-form.tsx — Bidhaa mpya's boxes (CAT-4), on their own page (new-product-screen.tsx), as Jack pictured them
// (5 Dec 2026), top to bottom:
//
//   Jina                                   Pumba ya mahindi
//   Majina mengine wanayosema wateja       pumba, bran
//   Inauzwa upande gani?                   ☐ Dawa   ☑ Vyakula
//   Inahesabiwa kwa                        ● kg  ○ lita  ○ kipande  ○ mita
//   Lebo                                   Mnyama: ☑ Ng'ombe ☐ Kuku …
//   ☐ Ina bechi na tarehe ya kuisha
//   ☐ Inauzwa kwa cheti cha daktari tu
//   Kipimo 1   Jina la kipimo  Mfuko 50 kg · mfuko / mifuko · Kimoja ni kg 50 · ☐ mzani · 65,000 · 62,000 · 60,000
//   Kipimo 2   Kilo · kilo / kilo · 1 · ☑ mzani · 1,400                                      [Ondoa kipimo hiki]
//   [+ Kipimo kingine]
//   [Hifadhi]
//
// One Hifadhi, all or nothing (add_product_with_units): the product, its sides, its tags and each kipimo with its price
// from the shop's today. The first kipimo is the default, the counter's first pick (CAT-2), so it has no Ondoa: a
// product always has one (product.unit_required).
//
// The sides offered are those where the person holds product.manage and price.change (sidesToAddOn): an Order writer
// on Vyakula alone sees Vyakula alone, ticked already, as a choice of one is no choice. The tags are the shop's own,
// from the server, a group of boxes per group, as the server sends them, by group then A to Z; none yet, a line says so
// (CAT-10 gives them a page).
//
// What the form can see itself is said at once, beside its box, in the server's own sentences, and nothing is sent: a
// name or a word left empty, no side, no base unit, a size or a price that isn't one. Money and sizes stay text, read
// with big.js, never a float (rule 3): typedAmount for whole shillings, typedSize for three places at most. The server
// checks the rest, P2's order of the three prices among them, and says each beside its box, a kipimo's beside that
// kipimo's (`units.1.factor`), counted from 0 as the list on the screen is.
//
// The ids are made on the phone (ADR-0007), the product's, each kipimo's and each price's, and sent again with every
// try of the same boxes: a send whose answer the network lost, tried again, gets the stored product back, never a
// second Pumba. A changed box gets new ids, as the server answers a repeated id with the product it stored, whatever
// the new send carries (worker-form.tsx).
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useId, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { api } from "@/api/client";
import { useApiErrorWords } from "@/api/errors";
import { aboutTheChange, answerOf, ApiRefusal } from "@/api/refusal";
import type { components } from "@/api/schema";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Choice } from "@/components/design/choice";
import { Field } from "@/components/design/field";
import { TextLink } from "@/components/design/text-link";
import { Tick, Ticks } from "@/components/design/ticks";
import type { SideKeys } from "@/features/people/who-is-here";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { newId } from "@/lib/ids";
import { typedAmount } from "@/lib/typed-amount";
import { typedSize } from "@/lib/typed-size";
import { UNIT_CODES, type UnitCode } from "@/lib/units";
import { useOnline } from "@/offline/network";

import {
  keepProduct,
  type Product,
  type Tag,
  TAG_GROUPS,
  type TagGroup,
  TAGS_PAGE,
} from "./products";

type NewProduct = components["schemas"]["NewProductRequest"];

/** One kipimo as it is typed: text in every box, read only as the form is sent. `key` names it on the screen alone.
 * + Ongeza kipimo's Sheet types one the same way (CAT-11, unit-sheets.tsx). */
export type UnitDraft = {
  key: string;
  name: string;
  wordOne: string;
  wordMany: string;
  factor: string;
  weighed: boolean;
  retail: string;
  jumla: string;
  floor: string;
};

export function emptyUnit(): UnitDraft {
  return {
    key: newId(),
    name: "",
    wordOne: "",
    wordMany: "",
    factor: "",
    weighed: false,
    retail: "",
    jumla: "",
    floor: "",
  };
}

/** The boxes of a kipimo that say their own mistake, by the names the server gives them (`units.1.factor`). Not
 * is_weighed: its tick has no line for one, so the server's word on it shows above Hifadhi (aboutTheChange), never
 * nowhere (CAT-4's review). */
export const UNIT_BOXES = [
  "name",
  "word_one",
  "word_many",
  "factor",
  "retail",
  "jumla",
  "floor",
] as const;

/** The product's own boxes, by the same names; a list's word (`sides.0`, `other_names.1`) shows beside its list. No
 * kipimo at all (product.unit_required, on `units`) shows above Hifadhi: never sent, as the first has no Ondoa. */
const PRODUCT_BOXES = [
  "name",
  "other_names",
  "sides",
  "base_unit",
  "tags",
] as const;

/** Whether the form shows a mistake of this name beside a box: the rest show above Hifadhi (aboutTheChange). */
function besideABox(field: string, units: number): boolean {
  const [head, place, box] = field.split(".");
  if (head === "units" && place !== undefined)
    return (
      Number(place) < units &&
      (UNIT_BOXES as readonly (string | undefined)[]).includes(box)
    );
  return (PRODUCT_BOXES as readonly (string | undefined)[]).includes(head);
}

/** The words customers say, as typed in one box, a comma between: "pumba, bran" is ["pumba", "bran"]. Badilisha reads
 * its box the same way (CAT-9). */
export function otherNamesOf(typed: string): string[] {
  return typed
    .split(",")
    .map((word) => word.trim())
    .filter((word) => word !== "");
}

/** The form's own checks, by the server's names for the boxes, as the codes the server would send. */
export type Checks = Record<string, string>;

/** A kipimo as it is sent, its sizes and money as strings read with big.js (rule 3). */
export type SentUnit = {
  name: string;
  word_one: string;
  word_many: string;
  factor: string;
  is_weighed: boolean;
  retail: string;
  jumla: string | null;
  floor: string | null;
};

/** One kipimo's boxes read for sending, and the mistakes the form can see itself put in `checks`, under the names
 * `at` gives each box: `units.1.factor` on Bidhaa mpya, `factor` on + Ongeza kipimo's Sheet (CAT-11), which holds one.
 * A name or a word left empty; a size or a price that isn't one; jumla and the floor may stay empty, none. */
export function readUnit(
  unit: UnitDraft,
  at: (box: (typeof UNIT_BOXES)[number]) => string,
  checks: Checks,
): SentUnit {
  const unitName = unit.name.trim();
  const one = unit.wordOne.trim();
  const many = unit.wordMany.trim();
  const factor = typedSize(unit.factor);
  const retail = typedAmount(unit.retail);
  // jumla and the floor may stay empty: none, as the server keeps it. Typed, they must be money.
  const jumla = unit.jumla.trim() === "" ? null : typedAmount(unit.jumla);
  const floor = unit.floor.trim() === "" ? null : typedAmount(unit.floor);
  if (unitName === "") checks[at("name")] = "selling_unit.name_blank";
  if (one === "") checks[at("word_one")] = "selling_unit.word_blank";
  if (many === "") checks[at("word_many")] = "selling_unit.word_blank";
  if (unit.factor.trim() === "") checks[at("factor")] = "required";
  else if (factor === null)
    checks[at("factor")] = "selling_unit.factor_invalid";
  if (unit.retail.trim() === "") checks[at("retail")] = "required";
  else if (retail === null) checks[at("retail")] = "price.retail_invalid";
  if (unit.jumla.trim() !== "" && jumla === null)
    checks[at("jumla")] = "price.jumla_invalid";
  if (unit.floor.trim() !== "" && floor === null)
    checks[at("floor")] = "price.floor_invalid";
  return {
    name: unitName,
    word_one: one,
    word_many: many,
    factor: factor ?? "",
    is_weighed: unit.weighed,
    retail: retail ?? "",
    jumla,
    floor,
  };
}

export function ProductForm({
  sides,
  tags,
  onSaved,
}: {
  /** The sides the person may start a product on (sidesToAddOn), in the server's order. */
  sides: SideKeys[];
  /** The shop's tags, by group then A to Z, as the server sends them. */
  tags: Tag[];
  /** Saved: the product as the server keeps it. */
  onSaved: (product: Product) => void;
}) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const online = useOnline();
  const store = useQueryClient();

  const [name, setName] = useState("");
  const [otherNames, setOtherNames] = useState("");
  // A choice of one is no choice: the person's one side, ticked already.
  const [onSides, setOnSides] = useState<string[]>(() =>
    sides.length === 1 && sides[0] ? [sides[0].id] : [],
  );
  const [baseUnit, setBaseUnit] = useState<UnitCode | null>(null);
  const [tagged, setTagged] = useState<string[]>([]);
  const [batches, setBatches] = useState(false);
  const [prescription, setPrescription] = useState(false);
  const [units, setUnits] = useState<UnitDraft[]>(() => [emptyUnit()]);
  const [own, setOwn] = useState<Checks>({});
  // The last send: what it carried, and its ids, so a try of the same boxes sends the same ids (see the top).
  const lastSend = useRef<{ carried: string; body: NewProduct } | null>(null);
  // + Kipimo kingine, for the keyboard to come back to once a kipimo is taken away with it on Ondoa.
  const addButton = useRef<HTMLButtonElement>(null);

  const save = useMutation({
    mutationFn: (body: NewProduct) =>
      answerOf(api.POST("/api/v1/catalog/products/", { body })),
    onSuccess: (product) => {
      keepProduct(store, product);
      onSaved(product);
    },
  });

  function change(key: string, part: Partial<UnitDraft>) {
    setUnits((all) =>
      all.map((unit) => (unit.key === key ? { ...unit, ...part } : unit)),
    );
  }

  function remove(key: string) {
    // The server's mistakes name each kipimo by its place, which this moves: the last answer's go with it. Never while
    // a send is on its way (Ondoa is held then): reset() would forget that send and switch Hifadhi on again, so a second
    // tap could send another form, and the first one's answer would land on a page without the kipimo just taken away
    // (CAT-4's review).
    save.reset();
    setOwn({});
    setUnits((all) => all.filter((unit) => unit.key !== key));
    addButton.current?.focus();
  }

  function send(event: FormEvent) {
    // The browser would send the form itself and load a new page; the app sends it instead.
    event.preventDefault();
    // The last send's refusal is about what was sent then: each tap shows only what it finds (worker-form.tsx).
    save.reset();
    const checks: Checks = {};
    const typedName = name.trim();
    if (typedName === "") checks.name = "product.name_blank";
    if (onSides.length === 0) checks.sides = "product.side_required";
    if (baseUnit === null) checks.base_unit = "required";
    const sent = units.map((unit, place) =>
      readUnit(unit, (box) => `units.${place}.${box}`, checks),
    );
    setOwn(checks);
    if (Object.keys(checks).length > 0 || baseUnit === null) return;
    const what = {
      name: typedName,
      other_names: otherNamesOf(otherNames),
      base_unit: baseUnit,
      sides: onSides,
      tags: tagged,
      tracks_batches: batches,
      prescription_only: prescription,
      units: sent,
    };
    // The same ids for a try of the same boxes; new ones once any of them changed.
    const carried = JSON.stringify(what);
    if (lastSend.current?.carried !== carried)
      lastSend.current = {
        carried,
        body: {
          ...what,
          id: newId(),
          units: sent.map((unit) => ({
            ...unit,
            id: newId(),
            price_id: newId(),
          })),
        },
      };
    save.mutate(lastSend.current.body);
  }

  // Where each mistake shows: beside its box, the form's own first, then the server's; a list's beside its list.
  const byField = fieldMessages(save.error);
  const said = (field: string): string | undefined => {
    const code = own[field];
    if (code !== undefined) return codeMessage(codes, code);
    if (byField[field] !== undefined) return byField[field];
    return Object.entries(byField).find(([name]) =>
      name.startsWith(`${field}.`),
    )?.[1];
  };
  // What no box names: an id taken, no network, no key, the server's own problem.
  const fields =
    save.error instanceof ApiRefusal ? Object.keys(save.error.body.fields) : [];
  const aboveTheButton = aboutTheChange(
    save.error,
    fields.filter((field) => besideABox(field, units.length)),
  );

  return (
    // noValidate: the browser's own checks would speak its language, not the shop's.
    <form noValidate onSubmit={send} className="grid gap-6">
      <Field
        label={t("form.name")}
        hint={t("form.nameHint")}
        error={said("name")}
        value={name}
        onChange={(event) => setName(event.target.value)}
        autoComplete="off"
        // As the server keeps it (Product.name, 100 characters).
        maxLength={100}
        // The person just asked for this form: the keyboard starts in its first box.
        autoFocus
      />
      <Field
        label={t("form.otherNames")}
        hint={t("form.otherNamesHint")}
        error={said("other_names")}
        value={otherNames}
        onChange={(event) => setOtherNames(event.target.value)}
        autoComplete="off"
      />
      <Ticks
        label={t("form.sides")}
        error={said("sides")}
        options={sides.map((side) => ({ value: side.id, label: side.name }))}
        value={onSides}
        onValueChange={setOnSides}
      />
      <Choice
        label={t("form.baseUnit")}
        hint={t("form.baseUnitHint")}
        error={said("base_unit")}
        options={UNIT_CODES.map((code) => ({
          value: code,
          label: t(`units.${code}`),
        }))}
        value={baseUnit}
        onValueChange={(code) => setBaseUnit(code as UnitCode)}
      />
      <TagBoxes
        tags={tags}
        value={tagged}
        onValueChange={setTagged}
        error={said("tags")}
      />
      <div className="grid gap-2">
        <Tick
          label={t("form.batches")}
          checked={batches}
          onCheckedChange={setBatches}
        />
        <Tick
          label={t("form.prescription")}
          checked={prescription}
          onCheckedChange={setPrescription}
        />
      </div>
      {units.map((unit, place) => (
        <UnitBoxes
          key={unit.key}
          unit={unit}
          place={place}
          baseUnit={baseUnit}
          said={(box) => said(`units.${place}.${box}`)}
          onChange={(part) => change(unit.key, part)}
          onRemove={place === 0 ? null : () => remove(unit.key)}
          busy={save.isPending}
        />
      ))}
      <div>
        {/* The second kind: the form keeps one main button, Hifadhi, as every form here does. */}
        <Button
          ref={addButton}
          kind="second"
          onClick={() => setUnits((all) => [...all, emptyUnit()])}
          // Held while Hifadhi's send is on its way, as Ondoa is: the form on the screen stays the form being saved.
          disabled={save.isPending}
        >
          {t("form.addUnit")}
        </Button>
      </div>
      <ApiErrorAlert error={aboveTheButton} />
      <div className="flex flex-wrap gap-3">
        {/* Switched off while it is sent, so a second tap sends nothing, and while offline, so nothing waits unsent
            while it looks done (worker-form.tsx); the ids would save it once anyway. */}
        <Button type="submit" disabled={save.isPending || !online}>
          {t("form.save")}
        </Button>
      </div>
    </form>
  );
}

/** The shop's tags, a group of boxes per group, in the order the server sends them; a line when the shop has none.
 * Badilisha ticks them the same way (CAT-9). */
export function TagBoxes({
  tags,
  value,
  onValueChange,
  error,
}: {
  tags: Tag[];
  value: string[];
  onValueChange: (value: string[]) => void;
  error?: string;
}) {
  const t = useTranslations("products");
  const id = useId();
  if (tags.length === 0)
    return (
      <div className="grid gap-2">
        <p className="text-base leading-snug font-semibold">{t("form.tags")}</p>
        {/* A new shop has none to tick: the line takes the person where they are made (CAT-10). */}
        <p>
          <TextLink href={TAGS_PAGE}>{t("form.noTags")}</TextLink>
        </p>
      </div>
    );
  const groups = TAG_GROUPS.filter((group) =>
    tags.some((tag) => tag.group === group),
  );
  // Every group of boxes inside one group named Lebo, its hint and the server's word on the tags tied to it, as Ticks
  // ties its own: a screen reader that enters Mnyama's boxes hears "Lebo" first, then "Mnyama" (CAT-4's review).
  return (
    <div
      role="group"
      aria-labelledby={`${id}-label`}
      // The mistake is said through the description: a group takes no aria-invalid of its own.
      aria-describedby={error ? `${id}-hint ${id}-error` : `${id}-hint`}
      className="grid gap-4"
    >
      <div className="grid gap-1">
        <p id={`${id}-label`} className="text-base leading-snug font-semibold">
          {t("form.tags")}
        </p>
        <p id={`${id}-hint`} className="text-base text-muted-foreground">
          {t("form.tagsHint")}
        </p>
        {error ? (
          <p
            id={`${id}-error`}
            className="text-base font-medium text-destructive"
          >
            {error}
          </p>
        ) : null}
      </div>
      {groups.map((group: TagGroup) => {
        const own = tags.filter((tag) => tag.group === group);
        return (
          <Ticks
            key={group}
            label={t(`tagGroups.${group}`)}
            options={own.map((tag) => ({ value: tag.id, label: tag.name }))}
            // Each group keeps its own ticks; the form keeps them all, in one list.
            value={value.filter((id) => own.some((tag) => tag.id === id))}
            onValueChange={(ticked) =>
              onValueChange([
                ...value.filter((id) => !own.some((tag) => tag.id === id)),
                ...ticked,
              ])
            }
          />
        );
      })}
    </div>
  );
}

/** One kipimo's boxes, under its own name, "Kipimo 2", with Ondoa kipimo hiki after the first. */
function UnitBoxes({
  unit,
  place,
  baseUnit,
  said,
  onChange,
  onRemove,
  busy,
}: {
  unit: UnitDraft;
  place: number;
  baseUnit: UnitCode | null;
  said: (box: (typeof UNIT_BOXES)[number]) => string | undefined;
  onChange: (part: Partial<UnitDraft>) => void;
  /** null for the first, the default, which always stays. */
  onRemove: (() => void) | null;
  /** Hifadhi's send is on its way: Ondoa waits for its answer (see remove() in ProductForm). */
  busy: boolean;
}) {
  const t = useTranslations("products");
  return (
    // A fieldset named by its legend: a screen reader says "Kipimo 2" as it enters its boxes, so two boxes named
    // "Jina la kipimo" are told apart.
    <fieldset className="grid gap-4 rounded-lg border border-input p-4">
      <legend className="px-1 text-lg font-semibold">
        {t("form.unit.title", { number: place + 1 })}
      </legend>
      {onRemove === null ? (
        <p className="text-muted-foreground">{t("form.unit.firstHint")}</p>
      ) : null}
      <UnitFields
        unit={unit}
        baseUnit={baseUnit}
        said={said}
        onChange={onChange}
        // A kipimo just added: the keyboard goes to its first box. The first is there from the start, after Jina.
        focusFirst={onRemove !== null}
      />
      {onRemove === null ? null : (
        <div>
          <Button kind="second" onClick={onRemove} disabled={busy}>
            {t("form.unit.remove")}
          </Button>
        </div>
      )}
    </fieldset>
  );
}

/** A kipimo's boxes alone, top to bottom: its name, its two words, its size, the scale's tick and its three prices.
 * Bidhaa mpya puts them in a fieldset of their own (UnitBoxes); + Ongeza kipimo's Sheet holds one (CAT-11). */
export function UnitFields({
  unit,
  baseUnit,
  said,
  onChange,
  focusFirst,
}: {
  unit: UnitDraft;
  /** What the size counts in, "Kimoja ni kg"; null before a base unit is picked. */
  baseUnit: UnitCode | null;
  said: (box: (typeof UNIT_BOXES)[number]) => string | undefined;
  onChange: (part: Partial<UnitDraft>) => void;
  /** Whether the keyboard starts in its name's box. */
  focusFirst: boolean;
}) {
  const t = useTranslations("products");
  return (
    <>
      <Field
        label={t("form.unit.name")}
        hint={t("form.unit.nameHint")}
        error={said("name")}
        value={unit.name}
        onChange={(event) => onChange({ name: event.target.value })}
        autoComplete="off"
        // As the server keeps it (SellingUnit.name, 40 characters).
        maxLength={40}
        autoFocus={focusFirst}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t("form.unit.wordOne")}
          hint={t("form.unit.wordOneHint")}
          error={said("word_one")}
          value={unit.wordOne}
          onChange={(event) => onChange({ wordOne: event.target.value })}
          autoComplete="off"
          // As the server keeps them (SellingUnit.word_one and word_many, 20 characters).
          maxLength={20}
        />
        <Field
          label={t("form.unit.wordMany")}
          hint={t("form.unit.wordManyHint")}
          error={said("word_many")}
          value={unit.wordMany}
          onChange={(event) => onChange({ wordMany: event.target.value })}
          autoComplete="off"
          maxLength={20}
        />
      </div>
      <Field
        // "Kimoja ni kg" once the base unit is picked: what the number counts.
        label={
          baseUnit === null
            ? t("form.unit.factorNoUnit")
            : t("form.unit.factor", { unit: t(`units.${baseUnit}`) })
        }
        hint={t("form.unit.factorHint")}
        error={said("factor")}
        value={unit.factor}
        onChange={(event) => onChange({ factor: event.target.value })}
        // A keypad with a point, for 0.5.
        inputMode="decimal"
        autoComplete="off"
      />
      <Tick
        label={t("form.unit.weighed")}
        checked={unit.weighed}
        onCheckedChange={(weighed) => onChange({ weighed })}
      />
      <Field
        label={t("form.unit.retail")}
        error={said("retail")}
        value={unit.retail}
        onChange={(event) => onChange({ retail: event.target.value })}
        // A number keypad: whole shillings, "65,000" or "65000" (typedAmount).
        inputMode="numeric"
        autoComplete="off"
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t("form.unit.jumla")}
          hint={t("form.unit.jumlaHint")}
          error={said("jumla")}
          value={unit.jumla}
          onChange={(event) => onChange({ jumla: event.target.value })}
          inputMode="numeric"
          autoComplete="off"
        />
        <Field
          label={t("form.unit.floor")}
          hint={t("form.unit.floorHint")}
          error={said("floor")}
          value={unit.floor}
          onChange={(event) => onChange({ floor: event.target.value })}
          inputMode="numeric"
          autoComplete="off"
        />
      </div>
    </>
  );
}
