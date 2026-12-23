// period.ts — the period Mauzo shows, a day, a month, a year, or the days between two dates (SALE-17): how the address
// writes it, the days it runs over, what ‹ › moves it to, and what it becomes when the sheet picks another kind. Rules
// only: no words, no screen, no call.
//
// The address says which, so going to a day from a month and back finds the month again:
//   /sales/?day=2026-12-22 · ?month=2026-12 · ?year=2026 · ?first=2026-12-01&last=2026-12-23
//
// Days, months and years are text, "2026-12-22", never a Date, which has a zone; and text of one shape sorts as days do.
import {
  isMonth,
  monthAfter,
  monthBefore,
  monthOf,
} from "@/features/attendance/attendance-month";
import {
  isDay,
  monthSpan,
  type Span,
  spanFrom,
} from "@/features/meals/meal-money";
import { dayAfter, dayBefore } from "@/lib/format";

import { SALES_PAGE } from "./sales";

/** The kinds, in the order the sheet offers them. */
export const PERIOD_KINDS = ["day", "month", "year", "dates"] as const;
export type PeriodKind = (typeof PERIOD_KINDS)[number];

/** A period ‹ › moves, by one of its own kind. */
export type MovablePeriod =
  | { kind: "day"; day: string }
  | { kind: "month"; month: string }
  | { kind: "year"; year: string };
/** Chosen dates have no next one to move to. */
export type Period = MovablePeriod | ({ kind: "dates" } & Span);

export function isMovable(period: Period): period is MovablePeriod {
  return period.kind !== "dates";
}

/** The year of a day, or of a month: "2026" of "2026-12-23". */
function yearOf(text: string): string {
  return text.slice(0, 4);
}

/** The period the address asks for, if it is one and not one to come: this month and this year are, though their last
 * days haven't come. Else the day the page opened on, or today, if the phone's date runs ahead of the server's: a typo
 * opens a page that works, never the server's refusal. */
export function periodFrom(
  asked: URLSearchParams | null,
  openedOn: string,
  today: string,
): Period {
  const day = asked?.get("day") ?? null;
  if (day !== null && isDay(day) && day <= today) return { kind: "day", day };
  const month = asked?.get("month") ?? null;
  if (month !== null && isMonth(month) && month <= monthOf(today))
    return { kind: "month", month };
  const year = asked?.get("year") ?? null;
  // From 2000 on, as the server takes no day before it (apps/sales/api/serializers.py).
  if (year !== null && /^2\d{3}$/.test(year) && year <= yearOf(today))
    return { kind: "year", year };
  const span = spanFrom(
    asked?.get("first") ?? null,
    asked?.get("last") ?? null,
  );
  if (span !== null && span.last <= today) return periodOfDates(span);
  return { kind: "day", day: openedOn <= today ? openedOn : today };
}

/** The period of two dates: the same one twice is that day, which shows its sales, not one row to tap. */
export function periodOfDates(span: Span): Period {
  return span.first === span.last
    ? { kind: "day", day: span.first }
    : { kind: "dates", ...span };
}

/** Mauzo's address on this period, as periodFrom reads it. */
export function periodPage(period: Period): string {
  switch (period.kind) {
    case "day":
      return `${SALES_PAGE}?day=${period.day}`;
    case "month":
      return `${SALES_PAGE}?month=${period.month}`;
    case "year":
      return `${SALES_PAGE}?year=${period.year}`;
    case "dates":
      return `${SALES_PAGE}?first=${period.first}&last=${period.last}`;
  }
}

/** The first and the last day of a period, both counted: whole, though this month's last day hasn't come. */
export function spanOf(period: Period): Span {
  switch (period.kind) {
    case "day":
      return { first: period.day, last: period.day };
    case "month":
      return monthSpan(period.month);
    case "year":
      return { first: `${period.year}-01-01`, last: `${period.year}-12-31` };
    case "dates":
      return { first: period.first, last: period.last };
  }
}

/** The day, the month or the year before this one. */
export function periodBefore(period: MovablePeriod): MovablePeriod {
  switch (period.kind) {
    case "day":
      return { kind: "day", day: dayBefore(period.day) };
    case "month":
      return { kind: "month", month: monthBefore(period.month) };
    case "year":
      return { kind: "year", year: String(Number(period.year) - 1) };
  }
}

/** The day, the month or the year after this one. */
export function periodAfter(period: MovablePeriod): MovablePeriod {
  switch (period.kind) {
    case "day":
      return { kind: "day", day: dayAfter(period.day) };
    case "month":
      return { kind: "month", month: monthAfter(period.month) };
    case "year":
      return { kind: "year", year: String(Number(period.year) + 1) };
  }
}

/** A period's last day that has come: today, for this month and this year. */
function lastDayGoneBy(period: Period, today: string): string {
  const { last } = spanOf(period);
  return last < today ? last : today;
}

/** The day, the month or the year the sheet's pick opens from what the page shows: the one that holds its last day. From
 * November, a day is 30 November; from 14 November, a month is November. */
export function periodOf(
  kind: MovablePeriod["kind"],
  from: Period,
  today: string,
): Period {
  if (from.kind === kind) return from;
  const day = lastDayGoneBy(from, today);
  switch (kind) {
    case "day":
      return { kind, day };
    case "month":
      return { kind, month: monthOf(day) };
    case "year":
      return { kind, year: yearOf(day) };
  }
}

/** What the sheet's two date boxes start on: the period on show, up to today. From a day, its month so far, as two boxes
 * holding one day would only show that day again. */
export function datesFrom(period: Period, today: string): Span {
  const last = lastDayGoneBy(period, today);
  return period.kind === "day"
    ? { first: `${monthOf(last)}-01`, last }
    : { first: spanOf(period).first, last };
}
