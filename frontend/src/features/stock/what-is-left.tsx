// what-is-left.tsx — how Mzigo says a number and a date (STK-10): "chupa 28" or "Hakuna", "inaisha 18/01/2027" or "muda
// umeisha tangu 01/05/2025", and the grey or red line they stand in. Shared by the list (stock-screen.tsx) and one
// product's page (product-stock-page.tsx), so the two can never say two things of one shelf.
//
// "use client": it asks use-intl for words (use-client.test.ts).
"use client";

import type { ReactNode } from "react";
import { useTranslations } from "use-intl";

import { Decimal } from "@/lib/decimal";
import { formatDay } from "@/lib/format";
import { type CountedUnit, stockText } from "@/lib/stock-words";

/** What is left, in the shop's own words, by the one function Uza writes it with. Nothing left says Hakuna, never
 * "Imeisha", which beside a medicine could be read as an expired one. */
export function useLeftWords() {
  const t = useTranslations("stockPage");
  const words = useTranslations();
  return (
    quantity: string,
    product: { base_unit: string; units: readonly CountedUnit[] },
  ) => {
    const left = new Decimal(quantity);
    return left.eq("0")
      ? t("nothing")
      : stockText(left, product, product.units, words);
  };
}

/** How a number stands, at its line's end. text-balance: a long one on a small phone breaks into two even rows, "mifuko
 * 26 +" over "kilo 35.5", and not at the last word, which would leave the 35.5 alone. */
export const NUMBER = "text-right text-balance tabular-nums";

/** When a lot expires, or the first of several, "bechi 2, ya kwanza inaisha 18/01/2027", and whether that day has gone
 * by; null for a product without lots, or with none left. A lot is good up to the day printed on its box, that day too.
 * `today` is the shop's, as the server counts it, never the phone's. */
export function useLotWords(today: string) {
  const t = useTranslations("stockPage.lots");
  return (lots: number, day: string | null) => {
    if (lots === 0) return null;
    if (day === null) return { words: t("unknown", { lots }), gone: false };
    if (day === today) return { words: t("endsToday", { lots }), gone: false };
    // Two days as text, year first, compare as days do.
    const gone = day < today;
    return {
      words: t(gone ? "ended" : "ends", { lots, day: formatDay(day) }),
      gone,
    };
  };
}

/** What a number below zero means (D10): more was sold than the book says came in. Nothing for any other number. */
export function BelowZero({ quantity }: { quantity: string }) {
  const t = useTranslations("stockPage");
  return new Decimal(quantity).lt("0") ? (
    <Note alarming>{t("belowZero")}</Note>
  ) : null;
}

/** A line under a name and its number, across both columns, in the pale grey; in red for what someone must look into,
 * whose words say it too. The space before it is for a screen reader, which may run two parts with none into one word. */
export function Note({
  alarming = false,
  children,
}: {
  alarming?: boolean;
  children: ReactNode;
}) {
  return (
    <>
      {" "}
      <span
        className={
          alarming
            ? "col-span-2 text-destructive"
            : "col-span-2 text-muted-foreground"
        }
      >
        {children}
      </span>
    </>
  );
}
