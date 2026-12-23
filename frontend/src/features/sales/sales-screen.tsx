// sales-screen.tsx — Mauzo, what the shop sold, on the phone of whoever sees its reports (SALE-17), as Jack pictured it
// (23 Dec 2026):
//
//   ←  Mauzo
//    ‹      Leo, Jumatano 23/12      ›
//   Jumla                  TSh 281,500
//   Dawa      mauzo 3       TSh 66,500
//   Vyakula   mauzo 2      TSh 215,000
//
//   12:03  Asha · Dawa           5,500
//          Sindano 5 ml, vipande 3
//          Sabuni ya mbwa, kipande 1
//   11:40  Baraka · Vyakula    140,000
//          Layers mash, mifuko 2
//   [ Onyesha zaidi ]
//
// Baba is at home in the evening, and opens it to see the day. The day is today's, on the shop's calendar, unless the
// address names an earlier one (?day=2026-12-22), so coming back to the page finds the day it was left on. A sale is
// listed on the day it was made, by its laptop's clock, however late it reached the server; one still on a laptop is in
// neither the list nor the total.
//
// An office screen: it asks the server through the store of server answers (rule 5), and needs the internet, which the
// office area says while it is gone. The totals and the sales are two reads, so either may fail alone, and the other
// still shows. The server keeps both to the sides where the person holds report.view.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useEffect, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button } from "@/components/design/button";
import { Card } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { useWordInAddress } from "@/components/tab-in-address";
import { usePagesClock } from "@/features/attendance/month-switch";
import { isDay } from "@/features/meals/meal-money";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { Decimal } from "@/lib/decimal";
import {
  formatAmount,
  formatCount,
  formatMoney,
  formatTime,
} from "@/lib/format";
import { shopToday } from "@/offline/rules";

import { DaySwitch } from "./day-switch";
import {
  DAY_PARAM,
  maySeeSales,
  type SaleRow,
  type SaleTotals,
  useDaySales,
  useDayTotals,
} from "./sales";

export function SalesScreen() {
  const t = useTranslations("sales");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Someone who may see no side's sales is told so, and nothing is asked for them: only a typed address brings them here.
  const may = who.data !== undefined && maySeeSales(who.data);
  const timezone = may ? who.data.shop.timezone : null;
  const [asked, choose] = useWordInAddress(DAY_PARAM);
  // The page's clock, as the month pages keep it: the day it opened on, kept until the person moves, and today, as it is
  // now, which › stops at.
  const { openedAt, now } = usePagesClock();
  // Today as the server last said it, as a phone's date can be wrong; the phone's own count, on the shop's clock, only
  // until it first answers. The latest one said: an answer kept from before midnight must not bring yesterday back.
  const [lastSaid, setLastSaid] = useState<string | null>(null);
  const today =
    lastSaid ?? (timezone === null ? null : shopToday(timezone, now));
  const day =
    timezone === null || today === null
      ? null
      : dayToShow(asked, shopToday(timezone, openedAt), today);
  const totals = useDayTotals(day);
  const sales = useDaySales(day);
  const said = totals.data?.today;
  if (said !== undefined && (lastSaid === null || said > lastSaid))
    setLastSaid(said);

  // "Subiri kidogo…", through the store's own tries too, and only once there is something to wait for.
  const waiting =
    who.isPending || (day !== null && (totals.isPending || sales.isPending));
  // Onyesha zaidi's own failure is said beside its button, under the sales that stay (SalesList).
  const salesError = sales.isFetchNextPageError ? null : sales.error;
  const heading = useRef<HTMLHeadingElement>(null);
  const askAgain = () => {
    if (totals.error !== null) void totals.refetch();
    if (salesError !== null) void sales.refetch();
    // The button goes with the reason it stood under, so the keyboard goes to the day being asked for.
    heading.current?.focus();
  };

  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader title={t("title")} />
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !may ? <p>{t("notAllowed")}</p> : null}
      {day !== null && today !== null ? (
        <DaySwitch
          day={day}
          today={today}
          onChoose={choose}
          headingRef={heading}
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
      <Failed error={totals.error} onAskAgain={askAgain} />
      {totals.data ? <Totals totals={totals.data} /> : null}
      {totals.error === null ? (
        <Failed error={salesError} onAskAgain={askAgain} />
      ) : null}
      {sales.data && timezone !== null ? (
        <SalesList
          // A new list for each day, so what one day's Onyesha zaidi was doing never moves the keyboard on another.
          key={day}
          sales={sales.data.pages.flatMap((page) => page.results)}
          timezone={timezone}
          moreError={sales.isFetchNextPageError ? sales.error : null}
          hasMore={sales.hasNextPage}
          loadingMore={sales.isFetchingNextPage}
          showMore={() => void sales.fetchNextPage()}
        />
      ) : null}
    </div>
  );
}

/** The day the page shows: the one the address names, if it is one and not one to come; else the day the page opened on,
 * or today, if the phone's date runs ahead of the server's. Days as text sort as days do. */
function dayToShow(
  asked: string | null,
  openedOn: string,
  today: string,
): string {
  if (asked !== null && isDay(asked) && asked <= today) return asked;
  return openedOn <= today ? openedOn : today;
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
            <span>{t("count", { count: side.count })}</span>{" "}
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
      const sale = list.current?.children[firstNew.current];
      if (sale instanceof HTMLElement) sale.focus();
      firstNew.current = null;
    } else if (moreError !== null) {
      // Refused: no sale of that press will come. Kept, the keyboard would jump the next time the list grew by itself.
      firstNew.current = null;
    }
  }, [shown, moreError]);

  if (shown === 0) return <p>{t("none")}</p>;
  return (
    <div className="grid gap-4">
      <Card className="py-0">
        <ul
          ref={list}
          role="list"
          aria-label={t("listLabel")}
          className="divide-y divide-border"
        >
          {sales.map((sale) => (
            <li
              key={sale.id}
              // Not a stop of the Tab key: only the place Onyesha zaidi moves the keyboard to.
              tabIndex={-1}
              className="grid grid-cols-[auto_1fr_auto] gap-x-4 gap-y-1 px-4 py-3 outline-none"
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

/** "12:03  Asha · Dawa  5,500", then what was sold, a line each: "Sindano 5 ml, vipande 3". */
function Sale({ sale, timezone }: { sale: SaleRow; timezone: string }) {
  const t = useTranslations("sales");
  const stock = useTranslations("stock");
  return (
    <>
      <span className="tabular-nums">{formatTime(sale.made_at, timezone)}</span>{" "}
      <span className="font-semibold">
        {t("who", { by: sale.by, side: sale.side })}
      </span>{" "}
      {/* No "TSh" on each: the total above says it (formatAmount). */}
      <span className="text-right font-semibold tabular-nums">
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
