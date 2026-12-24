// sales-screen.tsx — Mauzo, what the shop sold, on the phone of whoever sees its reports (SALE-17), as Jack pictured it
// (23 Dec 2026):
//
//   ←  Mauzo                               ←  Mauzo
//    ‹    Leo, Jumatano 23/12 ⌄    ›        ‹        Desemba 2026 ⌄        ›
//   Jumla                TSh 281,500       Jumla                TSh 700,000
//   Dawa     mauzo 3      TSh 66,500       Dawa     mauzo 5     TSh 120,000
//   Vyakula  mauzo 2     TSh 215,000       Vyakula  mauzo 4     TSh 580,000
//
//   Laptop ya Dawa: imetuma 12:05          Laptop ya Dawa: imetuma 12:05
//
//   12:03  Asha · Dawa         5,500       Jumatano 23/12   mauzo 5   281,500
//          Sindano 5 ml, vipande 3         Jumatatu 14/12   mauzo 4   418,500
//          Sabuni ya mbwa, kipande 1
//   11:40  Baraka · Vyakula  140,000
//          Layers mash, mifuko 2
//   [ Onyesha zaidi ]
//
// Baba is at home in the evening, and opens it to see the day. A tap on the day opens a sheet (choose-period.tsx) with a
// month, a year, or the days between two dates: a month and chosen dates show a row per day that sold, and a year a row
// per month, each opening its own. A sale opens its own page, with its prices and how it was paid (sale-page.tsx). The
// address holds the period (period.ts), so the back arrow goes from a sale to its day, and from a day to the month it was
// opened from. ‹ › and the sheet change the address in its place: only opening a row is a step to come back from.
//
// A sale is counted on the day it was made, by its laptop's clock, however late it reached the server; one still on a
// laptop is in neither the list nor the total. So a period that holds today says when each laptop last sent
// (last-sent.tsx), read just before the total and shown only with it, so the total holds all that was sent by then; and
// the page asks for all of it again every minute (sales.ts).
//
// An office screen: it asks the server through the store of server answers (rule 5), and needs the internet, which the
// office area says while it is gone. The totals and a day's sales are two reads, so either may fail alone, and the other
// still shows. The server keeps both to the sides where the person holds report.view.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Card } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { TextLink } from "@/components/design/text-link";
import { monthOf } from "@/features/attendance/attendance-month";
import { usePagesClock } from "@/features/attendance/month-switch";
import { sidesWhere, useWhoIsHere } from "@/features/people/who-is-here";
import { Decimal } from "@/lib/decimal";
import {
  formatAmount,
  formatCount,
  formatMoney,
  formatTime,
} from "@/lib/format";
import { shopToday } from "@/offline/rules";

import { ChoosePeriodSheet } from "./choose-period";
import { LastSent } from "./last-sent";
import {
  isMovable,
  type Period,
  periodAfter,
  periodBefore,
  periodFrom,
  periodPage,
  spanOf,
} from "./period";
import { PeriodSwitch, useDayWords, useMonthName } from "./period-switch";
import {
  maySeeSales,
  type RowsBy,
  salePage,
  type SaleRow,
  type SaleTotals,
  SEES_REPORTS,
  useAskAgain,
  useAskedEveryMinute,
  useDaySales,
  useSaleTotals,
} from "./sales";

export function SalesScreen({
  asked,
}: {
  /** What the address asks for, given again each time it changes (page.tsx). */
  asked: URLSearchParams | null;
}) {
  const t = useTranslations("sales");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Someone who may see no side's sales is told so, and nothing is asked for them: only a typed address brings them here.
  const may = who.data !== undefined && maySeeSales(who.data);
  const timezone = may ? who.data.shop.timezone : null;
  // The page's clock, as the month pages keep it: the day it opened on, kept until the person moves, and today, as it is
  // now, which › stops at.
  const { openedAt, now } = usePagesClock();
  // Both days as the server says them, as a phone's date can be wrong: the one it said first, and the latest, as an
  // answer kept from before midnight must not bring yesterday back. The phone's own count, on the shop's clock, only until
  // the server answers: by it alone, a phone a day behind opened on yesterday, with no "Leo" to say so (the review).
  const [serverSaid, setServerSaid] = useState<{
    first: string;
    latest: string;
  } | null>(null);
  const openedOn =
    serverSaid?.first ??
    (timezone === null ? null : shopToday(timezone, openedAt));
  const today =
    serverSaid?.latest ?? (timezone === null ? null : shopToday(timezone, now));
  // Read from the address at each draw, and kept nowhere else, so the page can never show one period under another's
  // address.
  const period =
    openedOn === null || today === null
      ? null
      : periodFrom(asked, openedOn, today);
  const rowsBy: RowsBy = period?.kind === "year" ? "month" : "day";
  const span = period && spanOf(period);
  // Whether the period holds today, so more may still come into it: none starts after today (periodFrom).
  const live = span !== null && today !== null && today <= span.last;
  const totals = useSaleTotals(span, rowsBy, live);
  // Only a day lists its sales: a month's would be hundreds of lines under a total nobody reaches.
  const day = period?.kind === "day" ? period.day : null;
  const sales = useDaySales(day);
  useAskedEveryMinute(live);
  const askForAll = useAskAgain();
  const said = totals.data?.today;
  if (said !== undefined && (serverSaid === null || said > serverSaid.latest))
    setServerSaid({ first: serverSaid?.first ?? said, latest: said });

  // In the address's own place, with no page more in the tab's history: the back arrow then leaves Mauzo, or goes to the
  // month a day was opened from, never through every day ‹ passed. null, never window.history.state, so Next.js notes
  // the new address (tab-in-address.ts).
  const moveTo = (next: Period) =>
    window.history.replaceState(null, "", periodPage(next));
  // From the period in the address now, not the one last drawn: Next.js draws a new address a moment later, longer on a
  // slow phone, and two quick taps on ‹ would both move from the same day, and one be lost.
  const moveBy = (step: "before" | "after") => {
    if (openedOn === null || today === null) return;
    const from = periodFrom(
      new URLSearchParams(window.location.search),
      openedOn,
      today,
    );
    if (!isMovable(from)) return;
    if (step === "before") moveTo(periodBefore(from));
    // › is greyed out only once the page is drawn again, so a quick tap may still come at today.
    else if (spanOf(from).last < today) moveTo(periodAfter(from));
  };
  const [choosing, setChoosing] = useState(false);
  const name = useRef<HTMLButtonElement>(null);
  const page = period === null ? null : periodPage(period);

  // Onyesha zaidi's own failure is said beside its button, under the sales that stay (SalesList). While the day is asked
  // again, the store still holds that failure and no longer says whose it was, so the page keeps it until the answer:
  // each minute's asking would move the reason up over the sales, as if they had failed (the review).
  const [moreFailed, setMoreFailed] = useState(false);
  if (!sales.isFetching && moreFailed !== sales.isFetchNextPageError)
    setMoreFailed(sales.isFetchNextPageError);
  const totalsError = useKeptError(totals.error, totals.isPending, page);
  const salesError = useKeptError(
    moreFailed ? null : sales.error,
    sales.isPending,
    page,
  );
  const failed =
    totalsError !== null ? "totals" : salesError !== null ? "sales" : null;
  useKeyboardOnTheName(page, failed, name);

  // Whether Jaribu tena was pressed, and no answer has come yet.
  const [pressed, setPressed] = useState(false);
  const askAgain = () => {
    setPressed(true);
    // For all of it, whichever failed: the total and the sales on one screen are then of one moment.
    void askForAll().finally(() => setPressed(false));
  };
  // "Subiri kidogo…", through the store's own tries too, and only once there is something to wait for. Not while a reason
  // stands there and the page asks again by itself: only for a press, which would seem to do nothing.
  const waiting =
    who.isPending ||
    pressed ||
    (period !== null &&
      ((totals.isPending && totalsError === null) ||
        (day !== null && sales.isPending && salesError === null)));

  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader title={t("title")} />
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !may ? <p>{t("notAllowed")}</p> : null}
      {period !== null && today !== null ? (
        <PeriodSwitch
          period={period}
          today={today}
          onMove={moveBy}
          onOpen={() => setChoosing(true)}
          nameRef={name}
        />
      ) : null}
      {period !== null && today !== null && choosing ? (
        <ChoosePeriodSheet
          period={period}
          today={today}
          onShow={(next) => {
            moveTo(next);
            setChoosing(false);
          }}
          onClose={() => setChoosing(false)}
          finalFocus={() => name.current}
        />
      ) : null}
      {/* Under the arrows, not above them: a line that came and went there would move ‹ away from the finger at each day.
          On the page from the start, and only its words change (offline-banner.tsx). */}
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* A failed read says why where its answer would be. A refresh that fails keeps what was last read, with the reason
          above it. When both fail, it is nearly always for the one reason, no network: said once, and asked again for
          both. */}
      <Failed error={totalsError} onAskAgain={askAgain} />
      {totals.data ? <Totals totals={totals.data} /> : null}
      {/* Under the total it explains, and never without it. */}
      {live && who.data && today && totals.data?.laptops !== undefined ? (
        <LastSent
          laptops={totals.data.laptops}
          sides={sidesWhere(who.data, SEES_REPORTS)}
          today={today}
          timezone={who.data.shop.timezone}
        />
      ) : null}
      {totalsError === null ? (
        <Failed error={salesError} onAskAgain={askAgain} />
      ) : null}
      {period !== null && period.kind !== "day" && totals.data && today ? (
        totals.data.rows.length === 0 ? (
          <p>{t(`none.${period.kind}`)}</p>
        ) : (
          // A new list for each period, so a row tapped never keeps the keyboard on another period's row.
          <Rows key={page} rows={totals.data.rows} by={rowsBy} today={today} />
        )
      ) : null}
      {day !== null && sales.data && timezone !== null ? (
        <SalesList
          // A new list for each day, so what one day's Onyesha zaidi was doing never moves the keyboard on another.
          key={day}
          sales={sales.data.pages.flatMap((each) => each.results)}
          timezone={timezone}
          moreError={moreFailed ? sales.error : null}
          hasMore={sales.hasNextPage}
          loadingMore={sales.isFetchingNextPage}
          showMore={() => void sales.fetchNextPage()}
        />
      ) : null}
    </div>
  );
}

/** Why a read failed, kept on show while it is asked again. The store forgets it at once when that read had never
 * brought anything, so each minute the reason and its Jaribu tena would go and come back, and take the keyboard's place
 * with them (the review). Only for the period it failed on (`page`). */
function useKeptError(
  error: Error | null,
  waiting: boolean,
  page: string | null,
): Error | null {
  const [last, setLast] = useState({ error, page });
  const shown = error ?? (waiting && last.page === page ? last.error : null);
  if (last.error !== shown || last.page !== page)
    setLast({ error: shown, page });
  return shown;
}

/** Moves the keyboard to the period's name once what it stood on has gone: another period shows, and the row that opened
 * it went with its list; or a read came at last, and its Jaribu tena went with its reason. Tab would start again at the
 * page's top. Never away from a place it still has, as ‹, pressed again and again. */
function useKeyboardOnTheName(
  page: string | null,
  /** Whose Jaribu tena is on show. */
  failed: "totals" | "sales" | null,
  name: { current: HTMLButtonElement | null },
) {
  const before = useRef({ page, failed });
  useEffect(() => {
    const was = before.current;
    before.current = { page, failed };
    const gone =
      (was.page !== null && was.page !== page) ||
      (was.failed !== null && was.failed !== failed);
    if (gone && document.activeElement === document.body)
      // Where the page stands is the browser's to say: back on a long month, it returns to the row that was tapped.
      name.current?.focus({ preventScroll: true });
  }, [page, failed, name]);
}

/** A row per day, "Jumatano 23/12  mauzo 5  281,500", or per month, "Desemba  mauzo 9  700,000", each opening its own. */
function Rows({
  rows,
  by,
  today,
}: {
  rows: SaleTotals["rows"];
  by: RowsBy;
  today: string;
}) {
  const t = useTranslations("sales");
  const dayWords = useDayWords(today);
  const monthName = useMonthName();
  return (
    <Card className="py-0">
      <ul
        role="list"
        aria-label={t(by === "month" ? "monthsLabel" : "daysLabel")}
        className="grid grid-cols-[1fr_auto_auto] gap-x-4 divide-y divide-border"
      >
        {rows.map((row) => (
          // relative: the row's link stretches over its whole line. The list's own columns, as in Totals.
          <li
            key={row.date}
            className="relative col-span-3 grid grid-cols-subgrid px-4 py-3"
          >
            <TextLink
              href={periodPage(
                by === "month"
                  ? { kind: "month", month: monthOf(row.date) }
                  : { kind: "day", day: row.date },
              )}
              // justify-self-start: the keyboard's ring goes around the words, not the whole column.
              className="justify-self-start after:absolute after:inset-0"
            >
              {by === "month" ? monthName(row.date) : dayWords(row.date)}
            </TextLink>{" "}
            <span className="text-right">
              {t("count", { count: row.count })}
            </span>{" "}
            <span className="text-right tabular-nums">
              {formatAmount(new Decimal(row.total))}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** Why a read brought nothing, and the way to ask again; nothing while there is no error. */
function Failed({
  error,
  onAskAgain,
}: {
  error: Error | null;
  onAskAgain: () => void;
}) {
  const t = useTranslations("sales");
  if (error === null) return null;
  return (
    <div className="grid justify-items-start gap-3">
      <ApiErrorAlert error={error} />
      <Button kind="second" size="normal" onClick={onAskAgain}>
        {t("tryAgain")}
      </Button>
    </div>
  );
}

/** "Jumla … TSh 281,500", then a line per side: "Dawa  mauzo 3  TSh 66,500". The spaces between a line's parts are for a
 * screen reader, which may run two parts with none into one word. */
function Totals({ totals }: { totals: SaleTotals }) {
  const t = useTranslations("sales");
  return (
    <Card className="gap-2 px-4 py-3">
      <p className="flex flex-wrap justify-between gap-x-4 text-xl font-semibold">
        <span>{t("total")}</span>{" "}
        <span className="tabular-nums">
          {formatMoney(new Decimal(totals.total))}
        </span>
      </p>
      {/* role="list" written out: Safari with VoiceOver stops calling a <ul> a list once its bullets are styled away. */}
      <ul
        role="list"
        aria-label={t("sidesLabel")}
        className="grid grid-cols-[1fr_auto_auto] gap-x-6 gap-y-2"
      >
        {totals.sides.map((side) => (
          <li
            key={side.id}
            // The list's own three columns, not three of each line's: a longer sum on one line would push its count aside,
            // and the sides' counts would no longer stand under each other.
            className="col-span-3 grid grid-cols-subgrid"
          >
            <span>{side.name}</span>{" "}
            <span className="text-right">
              {t("count", { count: side.count })}
            </span>{" "}
            <span className="text-right tabular-nums">
              {formatMoney(new Decimal(side.total))}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** The day's sales, a part each, and Onyesha zaidi while there are more; or that nobody sold. */
function SalesList({
  sales,
  timezone,
  moreError,
  hasMore,
  loadingMore,
  showMore,
}: {
  sales: SaleRow[];
  timezone: string;
  /** Why Onyesha zaidi brought nothing: said beside the button, where the person is, not above fifty sales. */
  moreError: Error | null;
  hasMore: boolean;
  loadingMore: boolean;
  showMore: () => void;
}) {
  const t = useTranslations("sales");
  const list = useRef<HTMLUListElement>(null);
  // The sale to move to once more come: the first new one. The button that asked may be gone by then, with the
  // keyboard's place (flags-screen.tsx).
  const firstNew = useRef<number | null>(null);
  const shown = sales.length;
  useEffect(() => {
    if (firstNew.current === null) return;
    if (shown > firstNew.current) {
      list.current?.querySelectorAll("a")[firstNew.current]?.focus();
      firstNew.current = null;
    } else if (moreError !== null) {
      // Refused: no sale of that press will come. Kept, the keyboard would jump the next time the list grew by itself.
      firstNew.current = null;
    }
  }, [shown, moreError]);
  // The sale the keyboard stands on. The server answers so many at a time, so a new sale pushes the oldest on show off
  // the list, to come again with Onyesha zaidi; with the keyboard on it, Tab would start again at the page's top.
  const standing = useRef<Element | null>(null);
  useEffect(() => {
    if (standing.current === null || standing.current.isConnected) return;
    standing.current = null;
    [...(list.current?.querySelectorAll("a") ?? [])].at(-1)?.focus();
  }, [sales]);

  if (shown === 0) return <p>{t("none.day")}</p>;
  return (
    <div className="grid gap-4">
      <Card className="py-0">
        <ul
          ref={list}
          onFocus={(event) => (standing.current = event.target)}
          // React keeps quiet while it takes a line away, so this hears the person leave, never the line.
          onBlur={() => (standing.current = null)}
          role="list"
          aria-label={t("listLabel")}
          className="divide-y divide-border"
        >
          {sales.map((sale) => (
            <li
              key={sale.id}
              // relative: the sale's link stretches over its whole line, as in Rows.
              className="relative grid grid-cols-[auto_1fr_auto] gap-x-4 gap-y-1 px-4 py-3"
            >
              <Sale sale={sale} timezone={timezone} />
            </li>
          ))}
        </ul>
      </Card>
      {hasMore ? (
        <div>
          <Button
            kind="second"
            size="normal"
            disabled={loadingMore}
            onClick={() => {
              firstNew.current = shown;
              showMore();
            }}
          >
            {t("more")}
          </Button>
        </div>
      ) : null}
      <ApiErrorAlert error={moreError} />
    </div>
  );
}

/** "12:03  Asha · Dawa  5,500", then what was sold, a line each: "Sindano 5 ml, vipande 3"; the whole of it opens the
 * sale's own page. */
function Sale({ sale, timezone }: { sale: SaleRow; timezone: string }) {
  const t = useTranslations("sales");
  const stock = useTranslations("stock");
  const id = useId();
  return (
    <>
      <span id={`${id}time`} className="tabular-nums">
        {formatTime(sale.made_at, timezone)}
      </span>{" "}
      {/* Named by its time and its sum too: one person sells many times a day, and a screen reader's list of links would
          say the same words again and again (flags-screen.tsx). */}
      <TextLink
        id={`${id}who`}
        href={salePage(sale.id)}
        aria-labelledby={`${id}time ${id}who ${id}total`}
        // The keyboard's ring around the words, as in Rows.
        className="justify-self-start after:absolute after:inset-0"
      >
        {t("who", { by: sale.by, side: sale.side })}
      </TextLink>{" "}
      {/* No "TSh" on each: the total above says it (formatAmount). */}
      <span id={`${id}total`} className="text-right font-semibold tabular-nums">
        {formatAmount(new Decimal(sale.total))}
      </span>
      {sale.lines.map((line, at) => (
        // By its place: a sale may hold one product twice, by the bag and by the kilo, and its lines never move.
        <span key={at} className="col-start-2 col-end-4">
          {" "}
          {t("sold", {
            product: line.product,
            count: formatCount(
              new Decimal(line.quantity),
              { one: line.word_one, many: line.word_many },
              (part) => stock("part", part),
            ),
          })}
        </span>
      ))}
    </>
  );
}
