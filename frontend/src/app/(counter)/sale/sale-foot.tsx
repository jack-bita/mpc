// sale-foot.tsx — the foot of the Uza screen (SALE-3): the sale's *Jumla* and *Pesa aliyotoa* with its *Chenji*, in one
// panel held at the bottom of the screen. On a phone a sale of many lines runs past the screen's end, and the seller
// must still see what the customer owes, and type the cash, without scrolling down to find them (the card's phone
// line). On a laptop the panel sits at the page's end as before, so it costs nothing there.
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import type { Big } from "big.js";
import type { Ref } from "react";
import { useTranslations } from "use-intl";

import { formatMoney } from "@/lib/format";

import { CashBox } from "./cash-box";

export function SaleFoot({
  total,
  given,
  onGiven,
  cashBox,
}: {
  /** The sale's *Jumla*; undefined while a line has no quantity, or the shop's step is still read. */
  total: Big | undefined;
  /** The cash typed, the screen's, so it goes with the sale. */
  given: string;
  onGiven: (typed: string) => void;
  /** The cash box, so Enter in an empty search can bring the keyboard here. */
  cashBox: Ref<HTMLInputElement>;
}) {
  const t = useTranslations("sale.lines");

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
      <CashBox typed={given} total={total} onType={onGiven} box={cashBox} />
    </div>
  );
}
