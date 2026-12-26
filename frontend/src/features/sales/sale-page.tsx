// sale-page.tsx — one sale's own page, opened by tapping its line on Mauzo (SALE-17), as drawn in the plan Jack
// approved (24 Dec 2026):
//
//   ←  Mauzo D1-0014
//
//   Leo, Jumatano 23/12, saa 12:03 mchana
//   Dawa
//   Ameuza: Asha
//
//   Sindano 5 ml · Kipande
//   3 × 500                         1,500
//   Sabuni ya mbwa · Kipande
//   1 × 4,000                       4,000
//
//   Jumla                       TSh 5,500
//   Taslimu                     TSh 5,500
//
// For when Baba asks about one sale: each thing's price, which the day's list leaves out, and how it was paid. Its number
// is the one its laptop gave it, which the printed receipt will carry (SALE-9). A price is the one agreed that day,
// whatever the price list says since (T4); a product's name is today's. Each sum is the server's: this page multiplies
// and adds nothing (ADR-0024).
//
// At /sales/view/?id=…, as the app has no [id] pages (ADR-0016): the page around it reads the id from the address. It
// asks GET /api/v1/sales/sales/{id}/, which keeps to the sides where the person holds report.view: a sale of another
// side is "not found", as another shop's is. The back arrow leads to the day it was opened from, or to Mauzo when the
// page was opened from outside the app.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { useDayWords } from "@/components/day-words";
import { Card } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { usePagesClock } from "@/features/attendance/month-switch";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { Decimal } from "@/lib/decimal";
import {
  dayPart,
  formatAmount,
  formatMoney,
  formatQuantity,
  formatTime,
} from "@/lib/format";
import { shopToday } from "@/offline/rules";

import { maySeeSales, type Sale, SALES_PAGE, useSale } from "./sales";

export function SaleScreen({ id }: { id: string | null }) {
  const t = useTranslations("sales");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Someone who may see no side's sales is told so, and nothing is asked for them (sales-screen.tsx).
  const may = who.data !== undefined && maySeeSales(who.data);
  const sale = useSale(id, may);
  const waiting = who.isPending || (id !== null && may && sale.isPending);

  return (
    <div className="grid max-w-2xl gap-6">
      {/* Until the sale comes, or when it was not found, "Mauzo": an address's id is no number anybody knows. */}
      <PageHeader
        title={
          sale.data ? t("page.title", { number: sale.data.number }) : t("title")
        }
        fallback={SALES_PAGE}
      />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !may ? <p>{t("notAllowed")}</p> : null}
      {may && id === null ? <p>{t("page.noSale")}</p> : null}
      {/* A failed read above the sale, not in its place: a refresh that fails keeps the sale last read on the screen. */}
      <ApiErrorAlert error={sale.error} />
      {may && sale.data ? (
        <>
          <Made sale={sale.data} timezone={who.data.shop.timezone} />
          <Sold sale={sale.data} />
        </>
      ) : null}
    </div>
  );
}

/** When, on which side, and by whom. */
function Made({ sale, timezone }: { sale: Sale; timezone: string }) {
  const t = useTranslations("sales");
  const attendance = useTranslations("attendance");
  // Only for "Leo", and for whether to say the year. By the phone's own date, which may be wrong: the server says today
  // with a period's totals, not with one sale (sales-screen.tsx), and the date itself stands beside the word.
  const { now } = usePagesClock();
  const today = shopToday(timezone, now);
  const dayWords = useDayWords(today);
  const madeOn = shopToday(timezone, Date.parse(sale.made_at));
  const day = dayWords(madeOn);
  return (
    <div className="grid gap-1">
      <p className="text-lg">
        {t("page.madeAt", {
          day: madeOn === today ? t("today", { day }) : day,
          time: attendance("timeOfDay", {
            time: formatTime(sale.made_at, timezone),
            part: dayPart(sale.made_at, timezone),
          }),
        })}
      </p>
      <p>{sale.side}</p>
      <p>{t("page.soldBy", { by: sale.by })}</p>
    </div>
  );
}

/** Each thing sold, "Sindano 5 ml · Kipande", then "3 × 500  1,500" under it; the total; and what was paid, a row per
 * payment. The spaces between a row's parts are for a screen reader, which may run two parts with none into one word. */
function Sold({ sale }: { sale: Sale }) {
  const t = useTranslations("sales");
  return (
    <Card className="gap-0 py-0">
      {/* role="list" written out: Safari with VoiceOver stops calling a <ul> a list once its bullets are styled away. */}
      <ul
        role="list"
        aria-label={t("page.linesLabel")}
        className="divide-y divide-border"
      >
        {sale.lines.map((line, at) => (
          // By its place: a sale may hold one product twice, by the bag and by the kilo, and its lines never move.
          <li
            key={at}
            className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 px-4 py-3"
          >
            <span className="col-span-2 font-semibold">
              {t("page.product", { product: line.product, unit: line.unit })}
            </span>{" "}
            <span className="tabular-nums">
              {t("page.countAndPrice", {
                count: formatQuantity(new Decimal(line.quantity)),
                price: formatAmount(new Decimal(line.unit_price)),
              })}
            </span>{" "}
            {/* No "TSh" on a line of the column that adds up to one that has it (formatAmount). */}
            <span className="text-right tabular-nums">
              {formatAmount(new Decimal(line.total))}
            </span>
          </li>
        ))}
      </ul>
      <div className="grid gap-1 border-t border-border px-4 py-3">
        <p className="flex flex-wrap justify-between gap-x-4 text-xl font-semibold">
          <span>{t("total")}</span>{" "}
          <span className="tabular-nums">
            {formatMoney(new Decimal(sale.total))}
          </span>
        </p>
        {sale.payments.map((payment, at) => (
          <p key={at} className="flex flex-wrap justify-between gap-x-4">
            <span>{t(`page.paid.${payment.method}`)}</span>{" "}
            <span className="tabular-nums">
              {formatMoney(new Decimal(payment.amount))}
            </span>
          </p>
        ))}
      </div>
    </Card>
  );
}
