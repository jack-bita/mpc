// choose-period.tsx — Onyesha mauzo ya: the kind of period Mauzo shows, picked in a sheet over the page (SALE-17), as Jack
// saw it drawn (23 Dec 2026), and as nothing opens in place on a page (CTRL-4):
//
//   ┌──────────────────────────────────┐
//   │ Onyesha mauzo ya                 │
//   │ ( ) Siku                         │
//   │ ( ) Mwezi                        │
//   │ ( ) Mwaka                        │
//   │ (•) Tarehe                       │
//   │ Kuanzia         [ 01/12/2026 ]   │
//   │ Hadi            [ 23/12/2026 ]   │
//   │ [ Ghairi ]           [ Onyesha ] │
//   └──────────────────────────────────┘
//
// Siku, Mwezi and Mwaka ask for no date: each opens the one that holds what the page shows (periodOf), and ‹ › moves from
// there. Tarehe alone has the two boxes, Kuanzia and Hadi, as on Hela ya chakula (Jack: the same words on both pages),
// with the same checks (problemsOf), each said beside its box before anything is asked.
//
// "use client": it asks use-intl for words (use-client.test.ts), and keeps what is picked.
"use client";

import { useState } from "react";
import { useTranslations } from "use-intl";

import { Choice } from "@/components/design/choice";
import { Field } from "@/components/design/field";
import { Sheet } from "@/components/design/sheet";
import {
  type DayProblem,
  type DayProblems,
  problemsOf,
} from "@/features/meals/meal-money";
import { codeMessage, useCodeWords } from "@/i18n/codes";

import {
  datesFrom,
  type Period,
  PERIOD_KINDS,
  type PeriodKind,
  periodOf,
  periodOfDates,
} from "./period";

/** What is wrong with a box, in the open book's words: the server's own sentences where it has one for it. */
function useProblemWords(): (
  problem: DayProblem | undefined,
) => string | undefined {
  const t = useTranslations("sales.choose");
  const codes = useCodeWords();
  return (problem) => {
    switch (problem) {
      case undefined:
        return undefined;
      case "required":
        return codeMessage(codes, "required");
      case "not_a_day":
        return t("notADay");
      case "in_future":
        return t("inFuture");
      case "backwards":
        return codeMessage(codes, "sale.days_backwards");
      case "too_many":
        return codeMessage(codes, "sale.too_many_days");
    }
  };
}

export function ChoosePeriodSheet({
  period,
  today,
  onShow,
  onClose,
  finalFocus,
}: {
  /** What the page shows, picked as the sheet opens. */
  period: Period;
  today: string;
  /** Onyesha: the page on this one. */
  onShow: (period: Period) => void;
  onClose: () => void;
  /** Where the keyboard goes as it closes: the period's name, which opened it. */
  finalFocus: () => HTMLElement | null;
}) {
  const t = useTranslations("sales.choose");
  const why = useProblemWords();
  const [kind, setKind] = useState<PeriodKind>(period.kind);
  const [span, setSpan] = useState(() => datesFrom(period, today));
  const [problems, setProblems] = useState<DayProblems>({});

  function show() {
    if (kind !== "dates") return onShow(periodOf(kind, period, today));
    const found = problemsOf(span, today);
    setProblems(found);
    if (found.first === undefined && found.last === undefined)
      onShow(periodOfDates(span));
  }

  return (
    <Sheet
      open
      onClose={onClose}
      title={t("title")}
      actionLabel={t("show")}
      onAction={show}
      finalFocus={finalFocus}
    >
      <Choice
        // The sheet's title asks the question already.
        label={t("title")}
        labelHidden
        options={PERIOD_KINDS.map((each) => ({
          value: each,
          label: t(`kind.${each}`),
        }))}
        value={kind}
        onValueChange={(picked) => setKind(picked as PeriodKind)}
      />
      {kind === "dates" ? (
        <>
          <Field
            label={t("first")}
            error={why(problems.first)}
            type="date"
            // The phone's calendar offers no day to come.
            max={today}
            value={span.first}
            onChange={(event) =>
              setSpan({ ...span, first: event.target.value })
            }
          />
          <Field
            label={t("last")}
            error={why(problems.last)}
            type="date"
            max={today}
            value={span.last}
            onChange={(event) => setSpan({ ...span, last: event.target.value })}
          />
        </>
      ) : null}
    </Sheet>
  );
}
