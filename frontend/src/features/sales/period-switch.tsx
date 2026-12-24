// period-switch.tsx — ‹ Leo, Jumatano 23/12 ›, the period Mauzo shows: its name, which opens the sheet that picks another
// (choose-period.tsx), between the two arrows that move it by a day, a month or a year (SALE-17); and the words of a
// period and of a day, which its rows use too.
//
// The arrows work as the months' own switch does (features/attendance/month-switch.tsx, whose comments say why each part
// is so): › stops at the period that holds today, greyed out but kept in the Tab order. Chosen dates have none.
//
// "use client": it asks use-intl for words (use-client.test.ts).
"use client";

import { ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import type { ReactNode, Ref } from "react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/design/button";
import type {
  MonthNumber,
  Weekday,
} from "@/features/attendance/attendance-month";
import { formatDay, formatDayMonth, weekdayOf } from "@/lib/format";

import { isMovable, type Period, spanOf } from "./period";

/** A day, "Jumatano 23/12", with its year only where it isn't this one: "23/12" is read at a glance, and in another year
 * it would name the wrong day. */
export function useDayWords(today: string): (day: string) => string {
  const t = useTranslations("sales");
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

/** The name of a month, "Desemba", of any of its days or of itself. */
export function useMonthName(): (month: string) => string {
  const names = useTranslations("attendanceMonth.monthNames");
  return (month) => names(month.slice(5, 7) as MonthNumber);
}

/** A period's name: "Leo, Jumatano 23/12", "Desemba 2026", "Mwaka 2026", "01/12/2026 hadi 20/12/2026". */
function usePeriodWords(today: string): (period: Period) => string {
  const t = useTranslations("sales");
  const months = useTranslations("attendanceMonth");
  const dayWords = useDayWords(today);
  const monthName = useMonthName();
  return (period) => {
    switch (period.kind) {
      case "day": {
        const day = dayWords(period.day);
        return period.day === today ? t("today", { day }) : day;
      }
      case "month":
        return months("monthTitle", {
          month: monthName(period.month),
          year: period.month.slice(0, 4),
        });
      case "year":
        return t("year", { year: period.year });
      case "dates":
        return t("dates", {
          first: formatDay(period.first),
          last: formatDay(period.last),
        });
    }
  };
}

export function PeriodSwitch({
  period,
  today,
  onMove,
  onOpen,
  nameRef,
}: {
  period: Period;
  today: string;
  /** ‹ or ›: the page moves by one of its own kind. Which one that is, the page works out as it is pressed. */
  onMove: (step: "before" | "after") => void;
  /** A tap on the period's name: the sheet. */
  onOpen: () => void;
  /** The name's button, for a page that moves the keyboard to it. */
  nameRef: Ref<HTMLButtonElement>;
}) {
  const t = useTranslations("sales");
  const words = usePeriodWords(today);
  const movable = isMovable(period) ? period : null;
  return (
    <nav
      aria-label={t("choose.title")}
      className={
        movable
          ? "grid grid-cols-[auto_1fr_auto] items-center gap-3"
          : "grid items-center"
      }
    >
      {movable ? (
        <Arrow
          name={t(`before.${movable.kind}`)}
          onPress={() => onMove("before")}
        >
          <ChevronLeft aria-hidden className="size-6" />
        </Arrow>
      ) : null}
      {/* Said as the period changes, and a heading, so a screen reader can jump to it. */}
      <h2 aria-live="polite" className="min-w-0">
        {/* A button with an edge and a small ⌄, so it is seen that a tap does something. As tall as its words need: on a
            narrow phone two dates take two lines. */}
        <Button
          ref={nameRef}
          kind="second"
          size="normal"
          aria-haspopup="dialog"
          className="h-auto min-h-(--control-normal) w-full py-1 text-lg whitespace-normal"
          onClick={onOpen}
        >
          {words(period)}
          <ChevronDown aria-hidden />
        </Button>
      </h2>
      {movable ? (
        <Arrow
          name={t(`after.${movable.kind}`)}
          // Nothing after the period that holds today has been sold yet.
          disabled={spanOf(movable).last >= today}
          onPress={() => onMove("after")}
        >
          <ChevronRight aria-hidden className="size-6" />
        </Arrow>
      ) : null}
    </nav>
  );
}

/** ‹ or ›: a square button as tall as a normal one, named by a word, as a screen reader can't read an arrow. */
function Arrow({
  name,
  disabled = false,
  onPress,
  children,
}: {
  name: string;
  disabled?: boolean;
  onPress: () => void;
  children: ReactNode;
}) {
  return (
    <Button
      kind="second"
      size="normal"
      aria-label={name}
      className="w-(--control-normal) px-0"
      disabled={disabled}
      focusableWhenDisabled
      onClick={onPress}
    >
      {children}
    </Button>
  );
}
