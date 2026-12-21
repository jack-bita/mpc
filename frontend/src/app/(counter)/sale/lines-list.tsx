// lines-list.tsx — *Mauzo haya* on the Uza screen (SALE-3): each line with its quantity box, its price, its total and
// its ✕, then the *Jumla*, and *Futa mauzo yote* behind a sheet that asks first (clear-sheet.tsx). It only shows and
// hands on what the seller does: the lines themselves and their sums are lines.ts's, kept by the screen.
//
// "use client": it asks use-intl for words, and keeps whether the sheet is open, in the browser.
"use client";

import { X } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/design/button";
import { Input } from "@/components/design/input";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";

import { type SaleLine, wholeQuantity, type Worked } from "./lines";

/** The sheet that asks before emptying the sale, loaded only at the tap (clear-sheet.tsx). */
const ClearSheet = lazy(() => import("./clear-sheet"));

/** The longest quantity a box takes: five digits (QUANTITY_MOST). */
const QUANTITY_DIGITS = 5;

export function LinesList({
  lines,
  worked,
  onQuantity,
  onRemove,
  onClear,
  afterClear,
  quantityBox,
}: {
  lines: readonly SaleLine[];
  /** Each line's sums and the *Jumla*; undefined while the shop's step is still read. */
  worked: Worked | undefined;
  onQuantity: (id: string, typed: string) => void;
  onRemove: (id: string) => void;
  onClear: () => void;
  /** Where the keyboard goes once the sale is cleared: the search, as the button that opened the sheet goes too. */
  afterClear: () => HTMLElement | null;
  /** Hands the screen each quantity box, by its line, so it can move the keyboard to a line just added. */
  quantityBox: (id: string, box: HTMLInputElement | null) => void;
}) {
  const t = useTranslations("sale.lines");
  const [asking, setAsking] = useState(false);

  if (lines.length === 0)
    return <p className="text-muted-foreground">{t("empty")}</p>;

  return (
    <section aria-labelledby="sale-lines" className="grid gap-3">
      <h2 id="sale-lines" className="text-xl font-semibold">
        {t("title")}
      </h2>
      <ul className="grid gap-2">
        {lines.map((line) => {
          // "Pumba ya mahindi · Kilo": the line's name, for its box, its ✕ and a screen reader.
          const name = t("name", {
            product: line.product.name,
            size: line.unit.name,
          });
          const wrong = wholeQuantity(line.quantity) === undefined;
          const total = worked?.lines.get(line.id)?.lineTotal;
          const errorId = `quantity-${line.id}`;
          return (
            <li
              key={line.id}
              aria-label={name}
              className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 rounded-lg border border-border p-3 sm:grid-cols-[1fr_7rem_auto_8rem_auto]"
            >
              <p className="col-span-2 font-semibold sm:col-span-1">{name}</p>
              <Input
                ref={(box) => quantityBox(line.id, box)}
                aria-label={t("quantity", { line: name })}
                aria-invalid={wrong || undefined}
                aria-describedby={wrong ? errorId : undefined}
                // The phone's number keys, not its letters (03 §14); whole numbers only, so no decimal key.
                inputMode="numeric"
                maxLength={QUANTITY_DIGITS}
                value={line.quantity}
                onChange={(event) => onQuantity(line.id, event.target.value)}
                // Its text chosen on arriving, so typing 2 replaces the 1 a pick wrote.
                onFocus={(event) => event.target.select()}
              />
              <p className="text-muted-foreground tabular-nums">
                {t("times", {
                  price: formatMoney(new Decimal(line.price.retail)),
                })}
              </p>
              <p className="text-right font-semibold tabular-nums">
                {total === undefined ? null : formatMoney(total)}
              </p>
              <Button
                kind="danger"
                size="normal"
                aria-label={t("remove", { line: name })}
                onClick={() => onRemove(line.id)}
              >
                <X aria-hidden />
              </Button>
              {wrong ? (
                <p id={errorId} className="col-span-full text-destructive">
                  {t("quantityInvalid")}
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
      <p className="flex items-baseline justify-between gap-4 text-2xl font-semibold">
        <span>{t("total")}</span>
        {/* Only once every line has a number: a total that left one out would be wrong. */}
        <span className="tabular-nums" aria-live="polite">
          {worked?.total === undefined ? null : formatMoney(worked.total)}
        </span>
      </p>
      <div>
        <Button kind="danger" size="normal" onClick={() => setAsking(true)}>
          {t("clear")}
        </Button>
      </div>
      {/* Asked first, in a sheet loaded at the tap (clear-sheet.tsx). Drawn only while open, so it goes with its words. */}
      {asking ? (
        <Suspense fallback={null}>
          <ClearSheet
            count={lines.length}
            onClose={() => setAsking(false)}
            onClear={onClear}
            afterClear={afterClear}
          />
        </Suspense>
      ) : null}
    </section>
  );
}
