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
// Enter, and 62012345 would open the drawer with 62 million. An amount that starts with 0 is refused too (Jack, the same
// day): a short code, 01234565, reads as 1,234,565, under that limit, and nobody counts 20,000 and writes 020000.
//
// After a save it stays, held, for the moment the laptop takes to read its own opening back: the screen under it then
// turns to "open" and takes the button and this sheet away together (open-drawer.tsx). Closing it itself, first, would
// hand the keyboard to a button about to vanish. Midnight can pass in that moment: the opening is then the day's just
// gone, and the new day's drawer is closed, so the sheet lets go as the day turns, and she opens it with the same amount.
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
import { useClockDay } from "@/offline/clock-today";
import { openDrawer } from "@/offline/drawer";
import { NeverFilled } from "@/offline/outbox";
import { shopToday } from "@/offline/rules";
import { useShopDatabase } from "@/offline/this-shop";

/** This much and more is no morning's cash: a scanned code, or a zero too many (the top). This screen's rule alone: the
 * server keeps an opening of any size its column holds. As big.js, whose strict mode refuses a plain number. */
const TOO_BIG = new Decimal("10000000");
/** A 0 with more digits after it: a scanned code, never an amount (the top). An empty drawer is one 0 alone. */
const STARTS_WITH_ZERO = /^0\d/;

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
  // The day the opening just saved is of: held until the screen reads it, but never into another day (the top). Without
  // this, a save caught by midnight would hold both buttons, and an update, until the page was loaded again.
  const [openedOn, setOpenedOn] = useState<string | null>(null);
  const day = useClockDay();
  const held =
    saving || (openedOn !== null && (day === undefined || day <= openedOn));
  // A counted drawer half typed: no update may reload the page under it (SYNC-13).
  useCounterBusy(true);

  const cash = typedCash(typed);
  // Said as it is typed, not only at *Fungua*: more digits put neither right, so it is never an amount half typed.
  const refused =
    cash === null
      ? null
      : STARTS_WITH_ZERO.test(typed.trim())
        ? "startsWithZero"
        : new Decimal(cash).gte(TOO_BIG)
          ? "tooBig"
          : null;

  async function save() {
    if (running.current || held || db === null || timezone === undefined)
      return;
    setProblem(null);
    if (cash === null) {
      setWrong(typed.trim() === "" ? "empty" : "notWhole");
      return;
    }
    // The box says why already.
    if (refused !== null) return;
    running.current = true;
    setSaving(true);
    try {
      const opening = await openDrawer(db, timezone, { account, cash, by });
      setOpenedOn(shopToday(timezone, Date.parse(opening.at)));
    } catch (error) {
      if (error instanceof NeverFilled) setProblem("firstSync");
      else {
        // A bug here, or a database that refused: a full disk, a browser that blocks storage. The drawer isn't open,
        // and she must know before the first customer.
        console.error("a drawer's opening was not saved", error);
        setProblem("failed");
      }
    } finally {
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
      busy={held}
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
        error={
          refused !== null ? t(refused) : wrong === null ? undefined : t(wrong)
        }
      />
      {/* On the page from the start, only its words change, so a screen reader says the amount as it is typed. */}
      <p role="status" className="text-3xl font-semibold tabular-nums">
        {cash === null || refused !== null
          ? null
          : formatMoney(new Decimal(cash))}
      </p>
      {problem === null ? null : (
        <Alert kind="danger">
          <AlertDescription>{t(problem)}</AlertDescription>
        </Alert>
      )}
    </Sheet>
  );
}
