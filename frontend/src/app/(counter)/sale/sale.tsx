// sale.tsx — the Uza screen (SALE-3, 04's card): a sale at the shop's laptop, from the search to the cash, read
// from the laptop alone, so it works the same with no internet (rule 5, ADR-0019). It owns who may use it, and the
// sale's lines while it is open: the search (find.tsx) adds to them, *Mauzo haya* (lines-list.tsx) shows them with
// their sums (lines.ts), and the foot (sale-foot.tsx) the *Jumla*, the cash with its change, and *Thibitisha*, which
// keeps the sale on the laptop (use-confirm.ts, SALE-4) and leaves the screen empty for the next customer, under a green
// line with the receipt's number (saved-line.tsx).
//
// Keyboard first (the card, Jack's choice: the laptop is the seller's): the whole sale with no mouse. Type, ↓ or
// Enter to a kipimo, Enter adds it and lands in its quantity, a number and Enter back to the search, its word chosen
// so the next replaces it; Enter in the empty search to the cash, and Enter there is *Thibitisha*.
//
// Only for someone holding both selling keys on this laptop's side (maySell, SALE-15's two keys). The welcome
// offers *Uza* to them alone; this screen asks again, as anyone at the counter may type its address.
//
// While this side's drawer isn't open today, the screen asks for it in place of the sale (drawer-first.tsx, CASH-1):
// between two sales, never over one, so a sale rung up as midnight passes stays, and is kept, and the drawer is asked for
// before the next. A side with no cash drawer isn't asked: *Thibitisha* says what is missing (use-confirm.ts).
//
// The lines live in this screen's memory only: leaving it, Toka, the idle lock or a reload empties the sale, as
// nothing is saved before *Thibitisha* (SALE-3's default). So while it has lines, or shows the
// green line of the sale just kept, the counter is busy, and no update reloads the page under them, in any tab
// (useCounterBusy, SYNC-13).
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
import { useDrawerToday } from "@/offline/drawer";
import { useRule } from "@/offline/reference";

import { NeedsAttention } from "../needs-attention";
import { DrawerFirst } from "./drawer-first";
import { FindProducts, type PickedBy } from "./find";
import type { FoundProduct, FoundSize } from "./found";
import { addOne, type SaleLine, stepOf, workOut } from "./lines";
import { LinesList } from "./lines-list";
import { SaleFoot } from "./sale-foot";
import { SavedLine } from "./saved-line";
import { useLineStocks } from "./stock-warning";
import { type KeptSale, useConfirm } from "./use-confirm";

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
      {/* The sales the server refused, by their receipts. Under the sale, never over it: nothing clears a refused record
          yet (04 §20), and a warning that stays for days must not push the search down at every customer. */}
      {allowed === true && <NeedsAttention />}
    </div>
  );
}

/** The sale itself, for someone who may sell: the search, and the lines it adds to. */
function TheSale() {
  const [lines, setLines] = useState<SaleLine[]>([]);
  // The cash the customer handed over, as typed: the screen's alone, gone with the sale.
  const [given, setGiven] = useState("");
  // What is typed in the search, and the sale just kept, until the next one starts.
  const [typed, setTyped] = useState("");
  const [kept, setKept] = useState<KeptSale | null>(null);
  // Busy while the green line shows too: an update that waited for the sale to end would reload the page the moment it
  // did, and take the change with it while the seller counts it out (SALE-4's review). The next product, the idle lock
  // or leaving the screen ends it, so no update waits for good.
  useCounterBusy(lines.length > 0 || kept !== null);

  // This side's drawer, read live. Asked for only with no line on the sale: once she has begun, nothing takes the sale off
  // the screen, neither midnight nor an opening the server refused. The green line of the sale just kept stays above the
  // question, as she may still be counting out the change.
  const drawer = useDrawerToday();
  const between = lines.length === 0;
  const closed =
    between && drawer?.state === "closed" ? drawer.account : undefined;
  // A moment as the screen opens: neither the sale nor the question yet, or the search would take the keyboard and go.
  const reading = between && drawer === undefined;

  // The step as the laptop holds it today; never a number of the screen's own (SALE-1's note). Undefined while it is
  // read, and for a damaged one (stepOf): the lines show, their totals blank until a good step is read.
  const stepText = useRule(ROUNDING_STEP, null);
  const step = useMemo(() => stepOf(stepText), [stepText]);
  const worked = useMemo(
    () => (step === undefined ? undefined : workOut(lines, step)),
    [lines, step],
  );

  // This side's stock of each product on the sale, and whether the side blocks selling past it (ADR-0010).
  const stocks = useLineStocks(lines);
  const side = useThisDevice()?.homeSide.id ?? null;
  const blocked = useRule(BLOCK_NEGATIVE, side) === "true";
  const { held, saving, problem, confirm, isSaving, forgetProblem } =
    useConfirm({
      lines,
      step,
      total: worked?.total,
      given,
      stocks,
      blocked,
    });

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
  const change = useCallback(
    (next: SaleLine[]) => {
      // Not while *Thibitisha* saves, a few milliseconds: the lines being saved are the sale, and the screen empties
      // once they are kept, so a line changed now would vanish unsold.
      if (isSaving()) return;
      latest.current = next;
      setLines(next);
      forgetProblem();
      // An empty sale has no cash: the next customer's starts blank.
      if (next.length === 0) setGiven("");
    },
    [isSaving, forgetProblem],
  );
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
      // The next customer's sale has begun: the last one's receipt and change are done with.
      setKept(null);
    },
    [change],
  );
  useEffect(() => {
    if (moveTo.current === null) return;
    quantityBoxes.current.get(moveTo.current)?.focus();
    moveTo.current = null;
  }, [lines]);

  // A tap on *Thibitisha*, or Enter in the cash box: the sale kept, and the screen ready for the next customer.
  async function finish() {
    const sale = await confirm();
    if (sale === undefined) return;
    setKept(sale);
    change([]);
    setTyped("");
    box.current?.focus();
  }

  return (
    <div className="grid gap-8">
      <SavedLine sale={kept} />
      {closed !== undefined ? (
        <DrawerFirst account={closed} />
      ) : reading ? null : (
        <>
          <FindProducts
            box={box}
            typed={typed}
            onTyped={setTyped}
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
              held={held}
              saving={saving}
              problem={problem}
              onConfirm={() => void finish()}
            />
          ) : null}
        </>
      )}
    </div>
  );
}
