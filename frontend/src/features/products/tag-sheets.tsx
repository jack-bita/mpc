// tag-sheets.tsx — Lebo za duka's two Sheets (CAT-10, Jack: "yes this", 17 Dec 2026):
//
//   + Ongeza lebo → Sheet: Kundi ( ) Mnyama ( ) Matumizi ( ) Chapa ( ) Aina · Jina [Nguruwe]
//                          · Maneno mengine wanayosema wateja [pig, pigs]                     [Ghairi] [Hifadhi]
//   → "Lebo Nguruwe imeongezwa kwenye Mnyama." · Nguruwe under Mnyama
//   A lebo's Badilisha → Sheet: Kundi: Matumizi. · Jina [Kupe] · Maneno mengine [dawa ya kupe, tick]
//                                                                                              [Ghairi] [Hifadhi]
//   → "Lebo Kupe imebadilishwa."
//
// The group is picked by the person, never for them: a word in the wrong group is found by the wrong search, so
// Hifadhi with none says "Jaza sehemu hii." beside Kundi, and sends nothing. Badilisha shows the group in words, never
// a box: a word moved to another group is another lebo (CAT-1). The other words are one box, split at commas as a
// product's other names are (otherNamesOf).
//
// Who may (CAT-1's rules): adding asks product.manage on a side at least, changing on every side of the shop, as a
// lebo changes how both sides' products are found. The server says which (`may_add`, `may_change`, from the services'
// own rules), and the buttons show only to whoever may: an Order writer on Vyakula alone adds Nguruwe, and has no
// Badilisha.
//
// + Ongeza lebo's id is made on the phone (ADR-0007), and sent again with every try of the same boxes, so an answer
// lost on a slow line makes one Nguruwe. After a change the shop's Lebo are read again, and the products too, whose
// pages and search show a lebo's name; what happened goes on the page's line (news-line.tsx). A Badilisha changed
// meanwhile (version_conflict), the Sheet closes and the line says so.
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
import { Button } from "@/components/design/button";
import { Choice } from "@/components/design/choice";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { codeMessage, useCodeWords } from "@/i18n/codes";
import { newId } from "@/lib/ids";
import { useOnline } from "@/offline/network";

import type { NewsLine } from "./news-line";
import { otherNamesOf } from "./product-form";
import { type ShopTag, TAG_GROUPS, type TagGroup } from "./products";

type NewTag = components["schemas"]["NewTagRequest"];
type ShopTags = components["schemas"]["ShopTags"];

/** Everything the catalog keeps in the store: the shop's Lebo, and the products, whose pages and search show a lebo's
 * name, all read again after a change. */
const CATALOG = ["catalog"] as const;

/** Which Sheet is open: + Ongeza lebo, or a lebo's Badilisha, by its id. */
type Open = { kind: "add" } | { kind: "change"; tagId: string } | null;

/** As the server keeps a name and each other word (Tag.name, Tag.synonyms, 40 characters). */
const WORD_MOST = 40;

/** The page's half of the Sheets: the buttons and the Sheet, each placed by the page; what happened goes on the page's
 * line (`news`). `tags`: the page's read, its may_ answers among it. */
export function useTagSheets(tags: ShopTags, news: NewsLine) {
  const t = useTranslations("products");
  const codes = useCodeWords();
  const store = useQueryClient();
  const [open, setOpen] = useState<Open>(null);
  // The button that opened the Sheet, for the keyboard to come back to after Ghairi.
  const opener = useRef<HTMLButtonElement | null>(null);
  // Whether the last close was a change, read as the Sheet goes (side-sheets.tsx).
  const afterChange = useRef(false);

  function said(sentence: string) {
    afterChange.current = true;
    setOpen(null);
    // Read again: the new or changed lebo on this page, on Bidhaa mpya's form, and on the products carrying it.
    void store.invalidateQueries({ queryKey: CATALOG });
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
    // Read again: a send whose answer was lost may have saved, and the page would not show it.
    void store.invalidateQueries({ queryKey: CATALOG });
  }

  const common = {
    onDone: said,
    onChangedMeanwhile: (code: string) => said(codeMessage(codes, code)),
    onCancel: cancelled,
    // After a change, the line; after Ghairi, the very button that opened it.
    finalFocus: () => (afterChange.current ? news.ref.current : opener.current),
  };
  const changing =
    open?.kind === "change"
      ? tags.tags.find((tag) => tag.id === open.tagId)
      : undefined;

  return {
    /** + Ongeza lebo, at the title row's far end: for whoever may add one. */
    addButton: tags.may_add ? (
      <Button
        size="normal"
        onClick={(event) => openSheet({ kind: "add" }, event)}
      >
        {t("tagSheet.add.button")}
      </Button>
    ) : null,
    /** A lebo's Badilisha, on its row: for whoever may change one. Named with the lebo, "Badilisha Kupe", as each row
     * has one. */
    changeButton: (tag: ShopTag) =>
      tags.may_change ? (
        <Button
          kind="second"
          size="normal"
          aria-label={t("tagSheet.change.title", { name: tag.name })}
          onClick={(event) =>
            openSheet({ kind: "change", tagId: tag.id }, event)
          }
        >
          {t("change")}
        </Button>
      ) : null,
    /** Mounted only while open, so a Sheet closed with Ghairi forgets what was typed (worker-actions.tsx). */
    sheet:
      open === null ? null : open.kind === "add" ? (
        <AddTagSheet {...common} />
      ) : changing ? (
        <ChangeTagSheet {...common} tag={changing} />
      ) : null,
  };
}

type SheetProps = {
  /** Done: the line to say. */
  onDone: (sentence: string) => void;
  /** The lebo changed since the page read it: the server's code. */
  onChangedMeanwhile: (code: string) => void;
  /** Ghairi or Esc. */
  onCancel: () => void;
  /** Where the keyboard goes as the Sheet goes (sheet.tsx). */
  finalFocus: () => HTMLElement | null;
};

/** The two boxes both Sheets share: the name and the other words. */
function WordFields({
  name,
  setName,
  words,
  setWords,
  said,
  focusName,
}: {
  name: string;
  setName: (typed: string) => void;
  words: string;
  setWords: (typed: string) => void;
  said: (box: string) => string | undefined;
  focusName: boolean;
}) {
  const t = useTranslations("products");
  return (
    <>
      <Field
        label={t("tagSheet.name")}
        hint={t("tagSheet.nameHint")}
        error={said("name")}
        value={name}
        onChange={(event) => setName(event.target.value)}
        autoComplete="off"
        maxLength={WORD_MOST}
        autoFocus={focusName}
      />
      <Field
        label={t("tagSheet.synonyms")}
        hint={t("tagSheet.synonymsHint")}
        // A word refused, too long, is said on the box (item_invalid): the table checks the list as one field.
        error={said("synonyms")}
        value={words}
        onChange={(event) => setWords(event.target.value)}
        autoComplete="off"
      />
    </>
  );
}

/** The Sheet's own word on a box, else the server's. */
function useSaid(error: Error | null, own: Record<string, string>) {
  const codes = useCodeWords();
  const { fieldMessages } = useApiErrorWords();
  const byField = fieldMessages(error);
  return (box: string): string | undefined =>
    own[box] !== undefined ? codeMessage(codes, own[box]) : byField[box];
}

/** + Ongeza lebo: a new lebo in its group, with the words customers say for it. */
function AddTagSheet({
  onDone,
  onCancel,
  finalFocus,
}: Omit<SheetProps, "onChangedMeanwhile">) {
  const t = useTranslations("products");
  const online = useOnline();
  const [group, setGroup] = useState<TagGroup | null>(null);
  const [name, setName] = useState("");
  const [words, setWords] = useState("");
  const [own, setOwn] = useState<Record<string, string>>({});
  const lastSend = useRef<{ carried: string; body: NewTag } | null>(null);

  const save = useMutation({
    mutationFn: (body: NewTag) =>
      answerOf(api.POST("/api/v1/catalog/tags/", { body })),
    onSuccess: (added) => {
      onDone(
        t("tagSheet.add.done", {
          name: added.name,
          group: t(`tagGroups.${added.group as TagGroup}`),
        }),
      );
    },
  });

  function send() {
    save.reset();
    const checks: Record<string, string> = {};
    if (group === null) checks.group = "required";
    setOwn(checks);
    if (group === null) return;
    const what = {
      group,
      name: name.trim(),
      synonyms: otherNamesOf(words),
    };
    // The same id for a try of the same boxes; a new one once any of them changed.
    const carried = JSON.stringify(what);
    if (lastSend.current?.carried !== carried)
      lastSend.current = { carried, body: { id: newId(), ...what } };
    save.mutate(lastSend.current.body);
  }

  const said = useSaid(save.error, own);
  const above = aboutTheChange(save.error, ["group", "name", "synonyms"]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("tagSheet.add.title")}
      description={t("tagSheet.add.description")}
      actionLabel={t("form.save")}
      onAction={send}
      busy={save.isPending}
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <Choice
        label={t("tagSheet.group")}
        error={said("group")}
        options={TAG_GROUPS.map((one) => ({
          value: one,
          label: t(`tagGroups.${one}`),
        }))}
        value={group}
        onValueChange={(picked) => setGroup(picked as TagGroup)}
      />
      <WordFields
        name={name}
        setName={setName}
        words={words}
        setWords={setWords}
        said={said}
        focusName={false}
      />
      {/* Who may, an id taken, no network. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}

/** A lebo's Badilisha: its name and the words customers say for it; its group shown, never changed. */
function ChangeTagSheet({
  tag,
  onDone,
  onChangedMeanwhile,
  onCancel,
  finalFocus,
}: SheetProps & { tag: ShopTag }) {
  const t = useTranslations("products");
  const online = useOnline();
  // The lebo as the page read it, kept for the Sheet's life: it sends the version it opened on, though the page may
  // read the list again meanwhile.
  const [opened] = useState(tag);
  const [name, setName] = useState(opened.name);
  const [words, setWords] = useState(opened.synonyms.join(", "));

  const change = useMutation({
    mutationFn: () =>
      answerOf(
        api.PATCH("/api/v1/catalog/tags/{id}/", {
          params: { path: { id: opened.id } },
          body: {
            version: opened.version,
            name: name.trim(),
            synonyms: otherNamesOf(words),
          },
        }),
      ),
    onSuccess: (changed) =>
      onDone(t("tagSheet.change.done", { name: changed.name })),
    onError: (error) => {
      if (error instanceof ApiRefusal && error.body.code === "version_conflict")
        onChangedMeanwhile(error.body.code);
    },
  });

  const said = useSaid(change.error, {});
  const above = aboutTheChange(change.error, ["name", "synonyms"]);

  return (
    <Sheet
      open
      onClose={onCancel}
      title={t("tagSheet.change.title", { name: opened.name })}
      description={t("tagSheet.change.description", {
        group: t(`tagGroups.${opened.group as TagGroup}`),
      })}
      actionLabel={t("form.save")}
      onAction={() => {
        change.reset();
        change.mutate();
      }}
      busy={change.isPending}
      actionDisabled={!online}
      finalFocus={finalFocus}
    >
      <WordFields
        name={name}
        setName={setName}
        words={words}
        setWords={setWords}
        said={said}
        focusName
      />
      {/* On the demo, the seed's Lebo; who may; no network. */}
      <ApiErrorAlert error={above} />
    </Sheet>
  );
}
