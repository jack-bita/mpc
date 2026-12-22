// sale.tsx — the Uza screen (SALE-3, 04's card): a sale at the shop's laptop, from the search to the cash, read
// from the laptop alone, so it works the same with no internet (rule 5, ADR-0019). It owns who may use it, and the
// sale's lines while it is open: the search (find.tsx) adds to them, *Mauzo haya* (lines-list.tsx) shows them with
// their sums (lines.ts), and the foot (sale-foot.tsx) the *Jumla* and the cash given its change. Nothing is saved
// yet: SALE-4 brings *Thibitisha*.
//
// Keyboard first (the card, Jack's choice: the laptop is the seller's): the whole sale with no mouse. Type, ↓ or
// Enter to a kipimo, Enter adds it and lands in its quantity, a number and Enter back to the search, its word chosen
// so the next replaces it; Enter in the empty search to the cash.
//
// Only for someone holding both selling keys on this laptop's side (maySell, SALE-15's two keys). The welcome
// offers *Uza* to them alone; this screen asks again, as anyone at the counter may type its address.
//
// The lines live in this screen's memory only: leaving it, Toka, the idle lock or a reload empties the sale, as
// nothing is saved before SALE-4 (the card's default). So while it has lines, the counter is busy, and no update
// reloads the page under them, in any tab (useCounterBusy, SYNC-13).
//
// "use client": it asks use-intl for words, keeps the sale, and reads the laptop's database, in the browser only.
"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { Alert } from "@/components/design/alert";
import { PageHeader } from "@/components/design/page-header";
import { useThisDevice } from "@/features/devices/this-device";
import { usePersonAtCounter } from "@/features/login/at-the-counter";
import { maySell } from "@/features/sales/may-sell";
import { useCounterBusy } from "@/offline/busy";
import { useRule } from "@/offline/reference";

import { FindProducts, type PickedBy } from "./find";
import type { FoundProduct, FoundSize } from "./found";
import { addOne, type SaleLine, stepOf, workOut } from "./lines";
import { LinesList } from "./lines-list";
import { SaleFoot } from "./sale-foot";
import { useLineStocks } from "./stock-warning";

/** The shop's rounding step, for the whole shop: prices are shared by the sides, so their rounding is too (CORE-4). */
const ROUNDING_STEP = "money.rounding_step";
/** Whether a side blocks selling more than its shelf holds: per side, as each side keeps its own stock (CORE-4). Off
 * by default: a warning, then a flag (ADR-0010). Only "true" blocks: a damaged row reads as off, as the default. */
const BLOCK_NEGATIVE = "stock.block_negative";

export function SaleScreen() {
  const t = useTranslations("sale");
  const device = useThisDevice();
  const person = usePersonAtCounter();

  // Still reading who is here, or which laptop this is: the title alone, never a "not allowed" that flashes
  // before Asha's row arrives.
  const allowed =
    person?.row && device ? maySell(person.row, device.homeSide.id) : undefined;

  return (
    <div className="flex flex-col gap-6">
      {/* The way back to the welcome, the counter's home (OPS-13). */}
      <PageHeader title={t("title")} fallback="/" />
      {allowed === false && <Alert kind="info">{t("notAllowed")}</Alert>}
      {allowed === true && <TheSale />}
    </div>
  );
}

/** The sale itself, for someone who may sell: the search, and the lines it adds to. */
function TheSale() {
  const [lines, setLines] = useState<SaleLine[]>([]);
  // The cash the customer handed over, as typed: the screen's alone, gone with the sale.
  const [given, setGiven] = useState("");
  useCounterBusy(lines.length > 0);

  // The step as the laptop holds it today; never a number of the screen's own (SALE-1's note). Undefined while it is
  // read, and for a damaged one (stepOf): the lines show, their totals blank until a good step is read.
  const stepText = useRule(ROUNDING_STEP, null);
  const worked = useMemo(() => {
    const step = stepOf(stepText);
    return step === undefined ? undefined : workOut(lines, step);
  }, [lines, stepText]);

  // This side's stock of each product on the sale, and whether the side blocks selling past it (ADR-0010).
  const stocks = useLineStocks(lines);
  const side = useThisDevice()?.homeSide.id ?? null;
  const blocked = useRule(BLOCK_NEGATIVE, side) === "true";

  // Where the keyboard goes: the search box, the screen's, the cash box, and each line's quantity box, by line.
  const box = useRef<HTMLInputElement>(null);
  const cashBox = useRef<HTMLInputElement>(null);
  const quantityBoxes = useRef(new Map<string, HTMLInputElement>());
  const quantityBox = useCallback(
    (id: string, element: HTMLInputElement | null) => {
      if (element === null) quantityBoxes.current.delete(id);
      else quantityBoxes.current.set(id, element);
    },
    [],
  );

  // A kipimo picked by hand: one more of it, and the keyboard to its line's quantity, so Asha types 2 at once. Moved
  // once the line is drawn, as a new line's box doesn't exist until then. A scan leaves the keyboard in the search: a
  // scanner types wherever the keyboard is, so a second scan in the quantity box would make the bag's 1 into 62012
  // bags (the review's find). There, a second scan of the bag makes 2.
  const moveTo = useRef<string | null>(null);
  // The lines as they are now, for a pick: two scans quicker than a draw must both count. Kept beside the state, and
  // the line's id made here, never inside React's state function, which React may run twice while it checks.
  const latest = useRef<SaleLine[]>([]);
  const change = useCallback((next: SaleLine[]) => {
    latest.current = next;
    setLines(next);
    // An empty sale has no cash: the next customer's starts blank.
    if (next.length === 0) setGiven("");
  }, []);
  const pick = useCallback(
    (item: FoundProduct, size: FoundSize, by: PickedBy) => {
      // Only a kipimo that can be added reaches here (canAdd), so its price is there; checked again, never assumed.
      const price = size.price;
      if (price === undefined) return;
      const { lines: next, changed } = addOne(
        latest.current,
        item.product,
        size.unit,
        price,
      );
      moveTo.current = by === "hand" ? changed : null;
      change(next);
    },
    [change],
  );
  useEffect(() => {
    if (moveTo.current === null) return;
    quantityBoxes.current.get(moveTo.current)?.focus();
    moveTo.current = null;
  }, [lines]);

  return (
    <div className="grid gap-8">
      <FindProducts
        box={box}
        onPick={pick}
        // Enter in the empty search: the products are in, on to the cash. Only with lines, as an empty sale has no
        // cash box; with none it does nothing.
        onEnterEmpty={() => cashBox.current?.focus()}
      />
      <LinesList
        lines={lines}
        worked={worked}
        quantityBox={quantityBox}
        onQuantity={(id, typed) =>
          change(
            latest.current.map((line) =>
              line.id === id ? { ...line, quantity: typed } : line,
            ),
          )
        }
        onRemove={(id) => {
          change(latest.current.filter((line) => line.id !== id));
          // Its ✕ goes with it: the keyboard back to the search, never lost on the page.
          box.current?.focus();
        }}
        onDone={() => {
          // The search's word chosen, so the next product's name replaces it at the first letter.
          box.current?.focus();
          box.current?.select();
        }}
        onClear={() => change([])}
        afterClear={() => box.current}
        stocks={stocks}
        blocked={blocked}
      />
      {lines.length > 0 ? (
        <SaleFoot
          total={worked?.total}
          given={given}
          onGiven={setGiven}
          cashBox={cashBox}
        />
      ) : null}
    </div>
  );
}
