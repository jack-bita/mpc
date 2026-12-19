// price-words.ts — how a product's prices read in words, the same on every screen that shows them (CAT-5): its page's
// Vipimo and the prices to come under them, Bei ya kununua, and Historia ya bei.
//
//   pricesLine → "TSh 65,000 · jumla 62,000 · chini 60,000"    costLine → "TSh 1,100 kwa kg"
//
// Whole shillings, as every price is: formatMoney refuses cents, loudly, so a missed rounding shows (SHOP-5).
//
// "use client": it takes use-intl's word function (use-client.test.ts), though it calls no hook itself.
"use client";

import type { useTranslations } from "use-intl";

import { Decimal } from "@/lib/decimal";
import { formatAmount, formatMoney } from "@/lib/format";

import type { UnitCode } from "@/lib/units";

type ProductWords = ReturnType<typeof useTranslations<"products">>;

/** A kipimo's three prices: jumla and the floor only when the shop set them (CAT-2). */
export function pricesLine(
  t: ProductWords,
  {
    retail,
    jumla,
    floor,
  }: { retail: string; jumla: string | null; floor: string | null },
): string {
  const parts = [formatMoney(new Decimal(retail))];
  if (jumla !== null)
    parts.push(t("page.jumla", { amount: formatAmount(new Decimal(jumla)) }));
  if (floor !== null)
    parts.push(t("page.floor", { amount: formatAmount(new Decimal(floor)) }));
  return parts.join(" · ");
}

/** A buying price, per the product's base unit, as the server keeps it (ProductCost). */
export function costLine(
  t: ProductWords,
  cost: string,
  baseUnit: string,
): string {
  return t("buying.perUnit", {
    amount: formatMoney(new Decimal(cost)),
    unit: t(`units.${baseUnit as UnitCode}`),
  });
}
