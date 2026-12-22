// lines-list.tsx — *Mauzo haya* on the Uza screen (SALE-3): each line with its quantity box, its price, its total and
// its ✕, then *Futa mauzo yote* behind a sheet that asks first (clear-sheet.tsx); the *Jumla* is in the screen's foot
// (sale-foot.tsx), held in view on a phone. Enter in a quantity box with a number hands the keyboard back to the
// search; with none, it says what the quantity must be, as leaving the box does. It only shows and hands on what the
// seller does: the lines themselves and their sums are lines.ts's, kept by the screen. And a warning under a product's
// last line when the sale takes more than this side's shelf holds (stock-warning.ts).
//
// "use client": it asks use-intl for words, and keeps whether the sheet is open, in the browser.
"use client";

import { CircleAlert, X } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/design/button";
import { Input } from "@/components/design/input";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";

import { type SaleLine, wholeQuantity, type Worked } from "./lines";
import { type LineStock, overStock } from "./stock-warning";
import { stockText } from "./stock-text";

/** The sheet that asks before emptying the sale, loaded only at the tap (clear-sheet.tsx). */
const ClearSheet = lazy(() => import("./clear-sheet"));

/** The longest quantity a box takes: five digits (QUANTITY_MOST). */
const QUANTITY_DIGITS = 5;

export function LinesList({
  lines,
  worked,
  onQuantity,
  onRemove,
  onDone,
  onClear,
  afterClear,
  quantityBox,
  stocks,
  blocked,
}: {
  lines: readonly SaleLine[];
  /** Each product's stock on this side, read live; undefined while it is read, so no warning shows yet. */
  stocks: ReadonlyMap<string, LineStock> | undefined;
  /** Whether this side's `stock.block_negative` is on today: the warning then says the shop blocks it. */
  blocked: boolean;
  /** Each line's sums; undefined while the shop's step is still read. */
  worked: Worked | undefined;
  onQuantity: (id: string, typed: string) => void;
  onRemove: (id: string) => void;
  /** Enter in a quantity box with a number: the line is done, the keyboard back to the search for the next product. */
  onDone: () => void;
  onClear: () => void;
  /** Where the keyboard goes once the sale is cleared: the search, as the button that opened the sheet goes too. */
  afterClear: () => HTMLElement | null;
  /** Hands the screen each quantity box, by its line, so it can move the keyboard to a line just added. */
  quantityBox: (id: string, box: HTMLInputElement | null) => void;
}) {
  const t = useTranslations("sale.lines");
  const stockWords = useTranslations("sale.stock");
  const words = useTranslations();
  const [asking, setAsking] = useState(false);
  // The lines whose quantity box was left, or given an Enter: only these say what a quantity must be. Asha empties
  // the box to write 3 over the 1, and a red line flashing up at her mid-typing would be a mistake she hasn't made.
  // Once said, it stays live: it goes the moment the number is right. The Jumla stays blank all the same while a
  // line has no number, as a total that left it out would be wrong.
  const [checked, setChecked] = useState<ReadonlySet<string>>(new Set());
  const check = (id: string) =>
    setChecked((was) => (was.has(id) ? was : new Set(was).add(id)));

  // The products the sale takes more of than the shelf holds, each warned of once, under its last line: a bag and a
  // kilo of pumba say it once, as the two take from one shelf.
  const over =
    stocks === undefined ? new Set<string>() : overStock(lines, stocks);
  const lastOf = new Map(lines.map((line) => [line.product.id, line.id]));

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
          const sayWrong = wrong && checked.has(line.id);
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
                aria-invalid={sayWrong || undefined}
                aria-describedby={sayWrong ? errorId : undefined}
                // The phone's number keys, not its letters (03 §14); whole numbers only, so no decimal key.
                inputMode="numeric"
                maxLength={QUANTITY_DIGITS}
                value={line.quantity}
                onChange={(event) => onQuantity(line.id, event.target.value)}
                // Its text chosen on arriving, so typing 2 replaces the 1 a pick wrote.
                onFocus={(event) => event.target.select()}
                onBlur={() => check(line.id)}
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  event.preventDefault();
                  // A line with no number keeps the keyboard, and says why: never a line left behind half done.
                  if (wrong) check(line.id);
                  else onDone();
                }}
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
              {sayWrong ? (
                <p id={errorId} className="col-span-full text-destructive">
                  {t("quantityInvalid")}
                </p>
              ) : null}
              {over.has(line.product.id) &&
              lastOf.get(line.product.id) === line.id ? (
                // A warning, never a stop (ADR-0010): the faded red the shop keeps for warnings (ADR-0039).
                <p className="col-span-full flex items-start gap-2 font-medium text-destructive">
                  <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
                  {stockWords(blocked ? "overBlocked" : "over", {
                    stock: stockText(
                      stocks?.get(line.product.id)?.stock ?? new Decimal("0"),
                      line.product,
                      stocks?.get(line.product.id)?.units ?? [],
                      words,
                    ),
                  })}
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
      <div>
        <Button kind="danger" size="normal" onClick={() => setAsking(true)}>
          {t("clear")}
        </Button>
      </div>
      {/* Asked first, in a sheet loaded at the tap (clear-sheet.tsx). Drawn only while open, so it goes with its
          words. */}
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
