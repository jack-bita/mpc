// sale-foot.tsx — the foot of the Uza screen (SALE-3): the sale's *Jumla*, *Pesa aliyotoa* with its *Chenji*, and
// *Thibitisha* (SALE-4) with why it can't be pressed yet, in one panel held at the bottom of the screen. On a phone a
// sale of many lines runs past the screen's end, and the seller must still see what the customer owes, and type the
// cash, without scrolling down to find them (the card's phone line). On a laptop the panel sits at the page's end as
// before, so it costs nothing there.
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import type { Big } from "big.js";
import type { Ref } from "react";
import { useTranslations } from "use-intl";

import { Alert } from "@/components/design/alert";
import { Button } from "@/components/design/button";
import { formatMoney } from "@/lib/format";

import { CashBox } from "./cash-box";
import type { Held } from "./confirm";
import type { SaveProblem } from "./use-confirm";

export function SaleFoot({
  total,
  given,
  onGiven,
  cashBox,
  held,
  saving,
  problem,
  onConfirm,
}: {
  /** The sale's *Jumla*; undefined while a line has no quantity, or the shop's step is still read. */
  total: Big | undefined;
  /** The cash typed, the screen's, so it goes with the sale. */
  given: string;
  onGiven: (typed: string) => void;
  /** The cash box, so Enter in an empty search can bring the keyboard here. */
  cashBox: Ref<HTMLInputElement>;
  /** Why the sale can't be saved yet, or undefined when it can. */
  held: Held | undefined;
  /** The save is on its way: a moment, on the laptop alone. */
  saving: boolean;
  /** Why the last save failed; null once the seller tries again or changes the sale. */
  problem: SaveProblem | null;
  onConfirm: () => void;
}) {
  const t = useTranslations("sale.lines");
  const confirmWords = useTranslations("sale.confirm");

  const why =
    held?.kind === "noTotal" || held?.kind === "noDrawer"
      ? confirmWords(`held.${held.kind}`)
      : held?.kind === "lots" ||
          held?.kind === "gone" ||
          held?.kind === "overStock"
        ? confirmWords(`held.${held.kind}`, { product: held.product })
        : null;

  return (
    // Sticky, not fixed: it keeps its place in the page, so nothing hides under it on a laptop, and holds to the
    // screen's bottom only while the page runs past it. The page's own white behind it and a line on top, so the lines
    // scrolling under it never show through.
    <div className="sticky bottom-0 grid gap-3 border-t border-border bg-background py-4">
      <p className="flex items-baseline justify-between gap-4 text-2xl font-semibold">
        <span>{t("total")}</span>
        {/* Only once every line has a number: a total that left one out would be wrong. */}
        <span className="tabular-nums" aria-live="polite">
          {total === undefined ? null : formatMoney(total)}
        </span>
      </p>
      <CashBox
        typed={given}
        total={total}
        onType={onGiven}
        onEnter={onConfirm}
        box={cashBox}
      />
      {/* On the page from the start, so a screen reader says the reason as it changes. Cash that is short or no number
          is said by the cash box, just above: said again here, it would only be louder. While the laptop's own rows
          are read, for a moment, there is nothing to say. */}
      <p role="status" className={why === null ? "sr-only" : "text-lg"}>
        {why}
      </p>
      {problem === null ? null : (
        <Alert kind="danger">{confirmWords(problem)}</Alert>
      )}
      <Button
        className="w-full"
        disabled={held !== undefined || saving}
        onClick={onConfirm}
      >
        {confirmWords("action")}
      </Button>
    </div>
  );
}
