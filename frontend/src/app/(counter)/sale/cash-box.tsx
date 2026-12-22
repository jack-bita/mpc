// cash-box.tsx — *Pesa aliyotoa* on the Uza screen (SALE-3): the box for the cash the customer hands over, and under it
// the *Chenji* to give back, or what is still owed (*Bado*). The sum is cash.ts's; this only shows it.
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import type { Big } from "big.js";
import { type Ref, useRef } from "react";
import { useTranslations } from "use-intl";

import { Field } from "@/components/design/field";
import { formatMoney } from "@/lib/format";

import { CASH_DIGITS, cashBack } from "./cash";

/** How soon after the keyboard comes to an empty box an Enter is still the last box's: a seller who presses twice.
 * Longer than two quick presses, shorter than looking at the *Jumla* and choosing to confirm. */
const SECOND_PRESS_MS = 500;

/** A comma between each three digits: twelve digits written as 999,999,999,999. */
const CASH_LETTERS = CASH_DIGITS + 3;

export function CashBox({
  typed,
  total,
  onType,
  onEnter,
  box,
}: {
  typed: string;
  /** The sale's *Jumla*; undefined while a line has no quantity, when no change can be worked out. */
  total: Big | undefined;
  onType: (typed: string) => void;
  /** Enter in the box: the last step of a sale by keyboard, the same as a tap on *Thibitisha* (SALE-4). */
  onEnter: () => void;
  /** The box itself, for the screen to move the keyboard to. */
  box?: Ref<HTMLInputElement>;
}) {
  const t = useTranslations("sale.cash");
  // When the keyboard came to the box, on the page's own clock (an event's time), which no change of the laptop's moves.
  const arrivedAt = useRef<number | null>(null);
  const back = total === undefined ? undefined : cashBack(typed, total);

  return (
    <div className="grid max-w-md gap-2">
      <Field
        ref={box}
        label={t("given")}
        // The phone's number keys (03 §14): whole shillings, so no decimal point.
        inputMode="numeric"
        maxLength={CASH_LETTERS}
        value={typed}
        onChange={(event) => onType(event.target.value)}
        onFocus={(event) => {
          arrivedAt.current = event.timeStamp;
        }}
        onKeyDown={(event) => {
          if (event.key !== "Enter") return;
          event.preventDefault();
          // Nor the second of two quick presses in the empty search: the first brought the keyboard here, and an empty
          // box is the exact amount, so the second would sell. With an amount typed, Enter is meant.
          const secondPress =
            typed === "" &&
            arrivedAt.current !== null &&
            event.timeStamp - arrivedAt.current < SECOND_PRESS_MS;
          if (secondPress) return;
          // Never a key held down: Enter in the empty search brings the keyboard here, and the same press, still down,
          // repeats in this box; it would sell before the seller typed the cash.
          if (!event.repeat) onEnter();
        }}
        error={
          back?.kind === "invalid" || back?.kind === "tooMuch"
            ? t(back.kind)
            : undefined
        }
      />
      {/* On the page from the start, only its words change, so a screen reader says the change as it is worked out. */}
      <p role="status" className="text-2xl font-semibold tabular-nums">
        {back?.kind === "change"
          ? t("change", { amount: formatMoney(back.amount) })
          : back?.kind === "short"
            ? t("short", { amount: formatMoney(back.amount) })
            : null}
      </p>
    </div>
  );
}
