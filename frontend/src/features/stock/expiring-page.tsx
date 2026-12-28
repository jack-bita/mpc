// expiring-page.tsx — what expires soon, opened by the button on top of Mzigo (STK-11), as Jack chose it (27 Dec 2026):
//
//   ←  Zinazokaribia kuisha muda
//
//   Albendazole 2.5% 1 L            chupa 3
//   bechi ALB-002 · Dawa
//   muda umeisha tangu 20/12/2026
//   Ivermectin 1% 50 ml             chupa 8
//   bechi IVM-014 · Dawa
//   inaisha 21/01/2027 · siku 25 zimebaki
//
// Mzigo stands in the order of the names, so the medicine about to expire hides among the rest. Here the nearest date is
// on top, and one that has gone by is above them all, in red, until nothing is left of that lot: it is the one to take
// off the shelf today. A line is one lot, not one product, as two boxes of one medicine can end a year apart. One list
// for every side the person works on, each line naming its own, as what is urgent is urgent whichever shelf it stands on.
//
// How near is "soon" is the owner's rule, side by side (Onya kabla bidhaa haijaisha muda, in Mipangilio ya duka). The
// server reads it, orders the lots and counts the days, from the shop's today; the page counts nothing (ADR-0024). It
// answers the 100 nearest at most, so past that the page says how many of how many.
//
// At /stock/expiring/, as Mzigo's other pages. An office page, that asks again every minute as they do (ask-again.ts).
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useTranslations } from "use-intl";

import { useAskedEveryMinute, useKeptError } from "@/api/ask-again";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Card } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { TextLink } from "@/components/design/text-link";
import { useWhoIsHere } from "@/features/people/who-is-here";

import {
  type ExpiringLot,
  mayOpenStock,
  productStockPage,
  STOCK,
  STOCK_PAGE,
  useExpiring,
} from "./stock";
import { NUMBER, Note, useLeftWords, useLotWords } from "./what-is-left";

export function ExpiringScreen() {
  const t = useTranslations("stockPage");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Someone who works on no side is told so, and nothing is asked for them, as on Mzigo.
  const may = who.data !== undefined && mayOpenStock(who.data);
  const expiring = useExpiring(may);
  useAskedEveryMinute(STOCK, may);
  const error = useKeptError(
    expiring.error,
    expiring.fetchStatus !== "idle",
    null,
  );
  const waiting =
    who.isPending || (may && expiring.isPending && error === null);

  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader title={t("expiring.title")} fallback={STOCK_PAGE} />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !may ? <p>{t("notAllowed")}</p> : null}
      {/* A failed read above the lines, not in their place: a refresh that fails keeps those last read. */}
      <ApiErrorAlert error={error} />
      {may && expiring.data ? (
        <Lots
          rows={expiring.data.rows}
          count={expiring.data.count}
          today={expiring.data.today}
        />
      ) : null}
    </div>
  );
}

/** The lots, a line each, or that there are none; and how many of how many, when the server has more than it answers. */
function Lots({
  rows,
  count,
  today,
}: {
  rows: ExpiringLot[];
  /** How many there are in all. */
  count: number;
  /** The shop's today, as the server counts it. */
  today: string;
}) {
  const t = useTranslations("stockPage.expiring");
  if (rows.length === 0) return <p>{t("none")}</p>;
  return (
    <>
      <Card className="py-0">
        {/* role="list" written out: Safari with VoiceOver stops calling a <ul> a list once its bullets are styled away. */}
        <ul
          role="list"
          aria-label={t("title")}
          className="divide-y divide-border"
        >
          {rows.map((lot) => (
            <li
              key={lot.id}
              // As Mzigo's lines (stock-screen.tsx): the name takes the room the number leaves, and its link stretches
              // over the whole line.
              className="relative grid grid-cols-[minmax(0,1fr)_fit-content(50%)] gap-x-4 gap-y-1 px-4 py-3"
            >
              <Line lot={lot} today={today} />
            </li>
          ))}
        </ul>
      </Card>
      {count > rows.length ? (
        <p>{t("most", { shown: rows.length, count })}</p>
      ) : null}
    </>
  );
}

/** "Ivermectin 1% 50 ml  chupa 8", its lot and its side, and its date. The spaces between the parts are for a screen
 * reader, which may run two parts with none into one word. */
function Line({ lot, today }: { lot: ExpiringLot; today: string }) {
  const t = useTranslations("stockPage.expiring");
  const left = useLeftWords();
  // One lot, said as Mzigo says a product's only one: "inaisha 21/01/2027", "muda umeisha tangu 20/12/2026".
  const ends = useLotWords(today)(1, lot.expiry_date);
  return (
    <>
      <TextLink
        href={productStockPage(lot.product)}
        className="justify-self-start break-words after:absolute after:inset-0"
      >
        {lot.name}
      </TextLink>{" "}
      <span className={`${NUMBER} font-semibold`}>
        {left(lot.quantity, lot)}
      </span>{" "}
      {/* Not the pale grey of a note: the number is what someone looks for on the box in their hand. As printed there, it
          may be long, with no space to break at. */}
      <span className="col-span-2 break-words">
        {t("lot", { number: lot.lot_number, side: lot.side })}
      </span>
      {ends === null ? null : (
        <Note alarming={ends.gone}>
          {/* The day itself says "inaisha leo", and a day gone by has none left to count. */}
          {lot.days_left > 0
            ? t("daysLeft", { ends: ends.words, days: lot.days_left })
            : ends.words}
        </Note>
      )}
    </>
  );
}
