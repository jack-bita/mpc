// clear-sheet.tsx — *Futa mauzo yote?*, the sheet that asks before a sale is emptied (SALE-3). Asked first (Jack,
// ATT-6): one stray tap would throw away a sale half rung up.
//
// A file of its own, loaded only at the tap (lazy, lines-list.tsx): the sheet brings Base UI's dialog, about 20 KB,
// which would take the Uza screen past the counter's budget (03 §14) for a button most sales never press. The service
// worker keeps every built file, so it opens offline too.
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import { useTranslations } from "use-intl";

import { Sheet } from "@/components/design/sheet";

export default function ClearSheet({
  count,
  onClose,
  onClear,
  afterClear,
}: {
  /** How many lines the sale holds, for its sentence. */
  count: number;
  onClose: () => void;
  onClear: () => void;
  /** Where the keyboard goes once it closes: the search, as the button that opened it goes with the lines. */
  afterClear: () => HTMLElement | null;
}) {
  const t = useTranslations("sale.lines");
  return (
    <Sheet
      open
      onClose={onClose}
      title={t("clearTitle")}
      description={t("clearSure", { count })}
      actionLabel={t("clearAction")}
      actionKind="danger"
      finalFocus={afterClear}
      onAction={() => {
        onClose();
        onClear();
      }}
    >
      {null}
    </Sheet>
  );
}
