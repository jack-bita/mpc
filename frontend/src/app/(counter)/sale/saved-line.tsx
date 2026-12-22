// saved-line.tsx — the green line over the Uza screen once a sale is kept (SALE-4, Jack's drawing): its receipt's number,
// the *Jumla* and the *Chenji* to count out. It stays until the next product is added, as the seller reads the change
// from it after the lines are gone.
//
//   ✓ Mauzo yamehifadhiwa · Risiti V1-0012
//     Jumla: TSh 67,800 · Chenji: TSh 2,200
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import { CircleCheck } from "lucide-react";
import { useTranslations } from "use-intl";

import { formatMoney } from "@/lib/format";

import type { KeptSale } from "./use-confirm";

export function SavedLine({ sale }: { sale: KeptSale | null }) {
  const t = useTranslations("sale.confirm");
  return (
    // On the page from the start, only its words come and go, so a screen reader says them (alert.tsx). Hidden while
    // empty in a way that takes no room.
    <div
      role="status"
      className={
        sale === null
          ? "sr-only"
          : "flex items-start gap-3 rounded-lg border border-primary px-4 py-3"
      }
    >
      {sale === null ? null : (
        <>
          <CircleCheck
            aria-hidden
            className="mt-1 size-5 shrink-0 text-primary"
          />
          <div className="grid gap-1">
            <p className="text-lg font-semibold text-primary">
              {t("kept", { number: sale.number })}
            </p>
            <p className="text-lg tabular-nums">
              {sale.change === undefined
                ? t("total", { total: formatMoney(sale.total) })
                : t("totalAndChange", {
                    total: formatMoney(sale.total),
                    change: formatMoney(sale.change),
                  })}
            </p>
          </div>
        </>
      )}
    </div>
  );
}
