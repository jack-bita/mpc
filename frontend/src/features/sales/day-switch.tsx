// day-switch.tsx — ‹ Leo, Jumatano 23/12 ›, the day Mauzo shows and the two arrows that move it (SALE-17). It works as the
// months' own switch does (features/attendance/month-switch.tsx, whose comments say why each part is so): › stops at
// today, greyed out but kept in the Tab order, and the day's name is a heading that is said as it changes.
//
// "use client": it asks use-intl for words (use-client.test.ts).
"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Ref } from "react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/design/button";
import type { Weekday } from "@/features/attendance/attendance-month";
import {
  dayAfter,
  dayBefore,
  formatDay,
  formatDayMonth,
  weekdayOf,
} from "@/lib/format";

export function DaySwitch({
  day,
  today,
  onChoose,
  headingRef,
}: {
  day: string;
  today: string;
  onChoose: (day: string) => void;
  /** The day's heading, for a page that moves the keyboard to it. */
  headingRef?: Ref<HTMLHeadingElement>;
}) {
  const t = useTranslations("sales");
  const weekdays = useTranslations("attendanceMonth.weekdays");
  const words = {
    weekday: weekdays(String(weekdayOf(day)) as Weekday),
    // The year only where it isn't this one: "23/12" is read at a glance, and in another year it would name the wrong day.
    date:
      day.slice(0, 4) === today.slice(0, 4)
        ? formatDayMonth(day)
        : formatDay(day),
  };
  return (
    <nav
      aria-label={t("days")}
      className="grid grid-cols-[auto_1fr_auto] items-center gap-3"
    >
      <Button
        kind="second"
        size="normal"
        aria-label={t("before")}
        className="w-(--control-normal) px-0"
        onClick={() => onChoose(dayBefore(day))}
      >
        <ChevronLeft aria-hidden className="size-6" />
      </Button>
      <h2
        ref={headingRef}
        // Not a stop of the Tab key: only a place the page may move the keyboard to.
        tabIndex={-1}
        aria-live="polite"
        className="text-center text-xl font-semibold outline-none"
      >
        {t(day === today ? "today" : "day", words)}
      </h2>
      <Button
        kind="second"
        size="normal"
        aria-label={t("after")}
        className="w-(--control-normal) px-0"
        // Days as text sort as days do.
        disabled={day >= today}
        focusableWhenDisabled
        onClick={() => onChoose(dayAfter(day))}
      >
        <ChevronRight aria-hidden className="size-6" />
      </Button>
    </nav>
  );
}
