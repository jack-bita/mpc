// open-drawer-sheet.tsx — *Fungua droo*, the sheet where the morning's cash is typed (CASH-1). It owns what the box takes,
// and saving the opening, once, on this laptop (openDrawer, offline/drawer.ts).
//
//   Fungua droo
//   Hesabu pesa zilizomo kwenye droo sasa, kisha andika jumla yake.
//   Pesa zilizomo   [ 20,000 ]
//   TSh 20,000                      the same amount, in large print
//   [ Ghairi ]      [ Fungua ]
//
// The amount again in large print, as money (Jack, 30 Dec 2026): 200,000 typed for 20,000 is easy to miss in a box, and
// only a manager can put a wrong opening right, with a reason (CASH-4).
//
// 0 is an amount, a drawer counted and found empty; an empty box never is, as nobody counted. 10,000,000 or more is
// refused (Jack, 31 Dec 2026): no morning starts with it, but a scanner types a packet's code in this box and presses
// Enter, and 62012345 would open the drawer with 62 million.
//
// After a save it stays, held, for the moment the laptop takes to read its own opening back: the screen under it then
// turns to "open" and takes the button and this sheet away together (open-drawer.tsx). Closing it itself, first, would
// hand the keyboard to a button about to vanish.
//
// A file of its own, loaded at the tap (open-drawer.tsx says why).
//
// "use client": it asks use-intl for words, and writes the laptop's database, in the browser.
"use client";

import { useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { Alert, AlertDescription } from "@/components/design/alert";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import { useThisDevice } from "@/features/devices/this-device";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import { CASH_LETTERS, typedCash } from "@/lib/typed-amount";
import { useCounterBusy } from "@/offline/busy";
import { openDrawer } from "@/offline/drawer";
import { NeverFilled } from "@/offline/outbox";
import { useShopDatabase } from "@/offline/this-shop";

/** This much and more is no morning's cash: a scanned code, or a zero too many (the top). This screen's rule alone: the
 * server keeps an opening of any size its column holds. As big.js, whose strict mode refuses a plain number. */
const TOO_BIG = new Decimal("10000000");

/** What is wrong with the box as it was sent: nobody typed in it, or it is no whole amount. */
type BoxProblem = "empty" | "notWhole";
/** Why a save failed: no first sync yet, so the laptop can't number a record; or anything else, a full disk. */
type SaveProblem = "firstSync" | "failed";

export default function OpenDrawerSheet({
  account,
  by,
  onClose,
  finalFocus,
}: {
  account: string;
  by: string;
  onClose: () => void;
  /** Where the keyboard goes as it closes (sheet.tsx). */
  finalFocus: () => HTMLElement | null | undefined;
}) {
  const t = useTranslations("drawer.sheet");
  const db = useShopDatabase();
  const timezone = useThisDevice()?.shop.timezone;
  const [typed, setTyped] = useState("");
  const [wrong, setWrong] = useState<BoxProblem | null>(null);
  const [problem, setProblem] = useState<SaveProblem | null>(null);
  const [saving, setSaving] = useState(false);
  // Beside the state: two taps quicker than a draw both see `saving` as it was, and would open the drawer twice.
  const running = useRef(false);
  // A counted drawer half typed: no update may reload the page under it (SYNC-13).
  useCounterBusy(true);

  const cash = typedCash(typed);
  // Said as it is typed, not only at *Fungua*: more digits only make it bigger, so it is never an amount half typed.
  const tooBig = cash !== null && new Decimal(cash).gte(TOO_BIG);

  async function save() {
    if (running.current || db === null || timezone === undefined) return;
    setProblem(null);
    if (cash === null) {
      setWrong(typed.trim() === "" ? "empty" : "notWhole");
      return;
    }
    // The box says why already.
    if (tooBig) return;
    running.current = true;
    setSaving(true);
    try {
      await openDrawer(db, timezone, { account, cash, by });
      // Still held: the screen takes the sheet away as it reads the drawer open (the top).
    } catch (error) {
      if (error instanceof NeverFilled) setProblem("firstSync");
      else {
        // A bug here, or a database that refused: a full disk, a browser that blocks storage. The drawer isn't open,
        // and she must know before the first customer.
        console.error("a drawer's opening was not saved", error);
        setProblem("failed");
      }
      running.current = false;
      setSaving(false);
    }
  }

  return (
    <Sheet
      open
      onClose={onClose}
      title={t("title")}
      description={t("count")}
      actionLabel={t("save")}
      onAction={() => void save()}
      busy={saving}
      finalFocus={finalFocus}
    >
      <Field
        label={t("amount")}
        // The phone's number keys (03 §14): whole shillings, so no decimal point.
        inputMode="numeric"
        autoComplete="off"
        maxLength={CASH_LETTERS}
        value={typed}
        onChange={(event) => {
          setTyped(event.target.value);
          // The complaint was about what the box held then.
          setWrong(null);
        }}
        error={tooBig ? t("tooBig") : wrong === null ? undefined : t(wrong)}
      />
      {/* On the page from the start, only its words change, so a screen reader says the amount as it is typed. */}
      <p role="status" className="text-3xl font-semibold tabular-nums">
        {cash === null || tooBig ? null : formatMoney(new Decimal(cash))}
      </p>
      {problem === null ? null : (
        <Alert kind="danger">
          <AlertDescription>{t(problem)}</AlertDescription>
        </Alert>
      )}
    </Sheet>
  );
}
