// needs-attention.tsx — the records the server refused, as the counter shows them (SYNC-11, SYNC-8, 03 §6.3).
// It owns how a refused record is named; how each of the server's reasons reads is the app's (refused-record.ts), as the
// office's flag about the same record says it too (CTRL-4).
//
// The push sets a refused record aside on the laptop (`invalid`, push.ts): it stays in the outbox, marked,
// and is never sent again, as a resend gets the same no. Nothing on the server holds it: a refused clock-in
// never reached the attendance book. So someone must see it, and the manager decide: the counter lists each,
// read live (useNeedsAttention, outbox.ts), with what it was, why, and "tell the manager".
//
// Here, beside the counter's frame, for every counter screen: the clock-in screen shows it (SYNC-11), the sale
// screen (SALE-4) and the Droo page (CASH-1); the payment screens can show it the same way. A record is named by its
// kind when the counter knows it (a clock-in: who, which tap, when; a sale: who, its receipt, its total, when; a
// drawer's opening: who, how much, when), else by its number on this laptop.
//
// "use client": it asks use-intl for words, and reads the laptop's database, in the browser only.
"use client";

import { useId } from "react";
import { useTranslations } from "use-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/design/alert";
import { useThisDevice } from "@/features/devices/this-device";
import { useRefusedRecordWords } from "@/i18n/refused-record";
import { Decimal } from "@/lib/decimal";
import { dayPart, formatDate, formatMoney, formatTime } from "@/lib/format";
import { CLOCK, useClockDay } from "@/offline/clock-today";
import { DRAWER_OPENING, openingIn } from "@/offline/drawer";
import { type SetAside, useNeedsAttention } from "@/offline/outbox";
import { SALE } from "@/offline/receipts";
import { useStaff } from "@/offline/reference";
import { shopToday } from "@/offline/rules";

/** A total formatMoney can write: whole shillings, "67800.00", at most the twelve digits a money column holds. */
const WHOLE_SHILLINGS = /^[0-9]{1,12}(\.0{1,2})?$/;

/** A sale's receipt number and total, from its document; null for a damaged one (a bug's, or a rescue file's), as
 * formatMoney throws on a total it can't write, and a warning that stops on one record would hide every other. */
function saleOf(payload: unknown): { number: string; total: string } | null {
  const { number, total } = (payload ?? {}) as {
    number?: unknown;
    total?: unknown;
  };
  return typeof number === "string" &&
    typeof total === "string" &&
    WHOLE_SHILLINGS.test(total)
    ? { number, total }
    : null;
}

export function NeedsAttention() {
  const t = useTranslations("needsAttention");
  const why = useRefusedRecordWords();
  const attendance = useTranslations("attendance");
  const title = useId();
  const refused = useNeedsAttention();
  const staff = useStaff();
  const timezone = useThisDevice()?.shop.timezone;
  // Today, on the same clock and in the same zone as today's taps (clock-today.ts), to date the others.
  const today = useClockDay();

  // Nothing until the reads are in, and nothing while nothing was refused: most days, nothing at all.
  if (
    refused === undefined ||
    refused.length === 0 ||
    staff === undefined ||
    timezone === undefined
  )
    return null;
  // The shop's zone, known from here on: the functions below are hoisted, so TypeScript can't see the check
  // above from inside them, and reads this one.
  const zone: string = timezone;

  const nameOf = (staffId: string) =>
    staff.find((row) => row.id === staffId)?.display_name ?? t("unknownPerson");

  /** What the record was: a clock-in by who, which tap and when; a sale by who, the number on the customer's paper, its
   * total and when, so the manager finds it by that paper; a drawer's opening by who, how much and when, so he can ask
   * whoever counted it; any other kind by its number. Made on another day, with its date: a record set aside stays on
   * the laptop until someone clears it (04 §20), so Monday's must not read as today's on Friday. */
  function whatItWas({ document, device_seq }: SetAside): string {
    const day = shopToday(zone, Date.parse(document.client_time));
    const date = day === today ? null : formatDate(document.client_time, zone);
    const time = attendance("timeOfDay", {
      time: formatTime(document.client_time, zone),
      part: dayPart(document.client_time, zone),
    });
    const kind = (document.payload as { kind?: unknown } | null)?.kind;
    if (document.type === CLOCK && (kind === "in" || kind === "out")) {
      const clock = {
        name: nameOf(document.created_by),
        action: attendance(kind === "in" ? "clockIn" : "clockOut"),
        time,
      };
      return date ? t("clockOnDay", { ...clock, date }) : t("clock", clock);
    }
    const sold = document.type === SALE ? saleOf(document.payload) : null;
    if (sold !== null) {
      const sale = {
        name: nameOf(document.created_by),
        number: sold.number,
        total: formatMoney(new Decimal(sold.total)),
        time,
      };
      return date ? t("saleOnDay", { ...sale, date }) : t("sale", sale);
    }
    const opened =
      document.type === DRAWER_OPENING ? openingIn(document.payload) : null;
    if (opened !== null) {
      const opening = {
        name: nameOf(document.created_by),
        amount: formatMoney(new Decimal(opened.cash)),
        time,
      };
      return date
        ? t("openingOnDay", { ...opening, date })
        : t("opening", opening);
    }
    return date
      ? t("otherOnDay", { number: device_seq, date })
      : t("other", { number: device_seq });
  }

  return (
    // role="alert", from the danger kind: a screen reader says it as it comes. Named by its title, so a list of
    // the page's warnings reads "Kumbukumbu zilizokataliwa na seva".
    <Alert kind="danger" aria-labelledby={title}>
      <AlertTitle id={title}>{t("title")}</AlertTitle>
      <AlertDescription>
        <ul className="grid gap-2">
          {refused.map((each) => (
            <li key={each.document.id}>
              <p className="font-semibold">{whatItWas(each)}</p>
              <p>{why(each.reason)}</p>
            </li>
          ))}
        </ul>
        <p className="mt-3">{t("notAgain")}</p>
      </AlertDescription>
    </Alert>
  );
}
