// day-words.ts — a day in words, "Jumatano 23/12", as Mauzo's rows say it (SALE-17) and the lines that say when each
// laptop last sent, on Mauzo and on Mzigo (STK-10). Here, not in Mauzo's own files, so the laptops' part leans on no page
// that shows it.
//
// The weekdays' names are the month pages' (attendanceMonth), the only list of them in the books.
//
// "use client": it asks use-intl for words (use-client.test.ts).
"use client";

import { useTranslations } from "use-intl";

import type { Weekday } from "@/features/attendance/attendance-month";
import { formatDay, formatDayMonth, weekdayOf } from "@/lib/format";

/** A day, "Jumatano 23/12", with its year only where it isn't this one: "23/12" is read at a glance, and in another year
 * it would name the wrong day. */
export function useDayWords(today: string): (day: string) => string {
  const t = useTranslations("attendanceMonth");
  const weekdays = useTranslations("attendanceMonth.weekdays");
  return (day) =>
    t("day", {
      weekday: weekdays(String(weekdayOf(day)) as Weekday),
      date:
        day.slice(0, 4) === today.slice(0, 4)
          ? formatDayMonth(day)
          : formatDay(day),
    });
}
