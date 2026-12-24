// stock-screen.tsx — Mzigo, what is left of each product on a side, as Jack chose it (STK-10, 24 Dec 2026):
//
//   ←  Mzigo
//      Kilichobaki dukani sasa.
//   [ Dawa ]  Vyakula
//   [ Tafuta bidhaa  ]  [ Panga ]
//   Albendazole 2.5% 1 L         chupa 10
//   inaisha 07/05/2028
//   Cypermethrin pour-on 500 ml  Hakuna
//   Ivermectin 1% 50 ml          chupa 28
//   bechi 2, ya kwanza inaisha 18/01/2027
//   1–20 kati ya 45           [ ‹ ]  [ › ]
//
// Baba is at home, and reads what is on the shelves. A tab per side he sees; someone of one side has no tabs, only its
// name. Each number is in the shop's own words, by the one function Uza writes it with (stockText), so the two screens
// say the same of the same shelf. Nothing left says Hakuna, never "Imeisha", which beside a medicine could be read as an
// expired one. A number below zero, more sold than the book says came in (D10), shows its minus and says what it means.
//
// The search asks the server once the typing pauses, on the open side alone, by Bidhaa's own rules (products-screen.tsx).
// Panga opens a sheet with the order and how many to show (arrange-sheet.tsx), and ‹ › move from page to page. All of it
// is in the address, so the back arrow finds the list as it was; a new search, side, order or size starts at page 1, as
// page 3 of one list says nothing of another's.
//
// An office screen: it asks the server through the store of server answers (rule 5), and needs the internet, which the
// office area says while it is gone. The server keeps the stock to the sides the person works on.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { ArrowButton } from "@/components/arrow-button";
import { Button } from "@/components/design/button";
import { Card } from "@/components/design/card";
import { Input } from "@/components/design/input";
import { PageHeader } from "@/components/design/page-header";
import { Tabs } from "@/components/design/tabs";
import { useSlashToSearch } from "@/components/search-key";
import { useWordInAddress } from "@/components/tab-in-address";
import { useSettled } from "@/components/use-settled";
import { type SideKeys, useWhoIsHere } from "@/features/people/who-is-here";
import { Decimal } from "@/lib/decimal";
import { formatDay } from "@/lib/format";
import { stockText } from "@/lib/stock-words";

import { ArrangeSheet } from "./arrange-sheet";
import {
  type Arrangement,
  mayOpenStock,
  ORDER_AT_FIRST,
  ORDER_PARAM,
  orderFrom,
  PAGE_PARAM,
  pageFrom,
  SEARCH_MOST,
  SEARCH_PARAM,
  SIDE_PARAM,
  SIZE_AT_FIRST,
  SIZE_PARAM,
  sizeFrom,
  type StockPage,
  type StockRow,
  useStock,
} from "./stock";

const NO_SIDES: SideKeys[] = [];

export function StockScreen() {
  const t = useTranslations("stockPage");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  const sides = who.data?.permissions.sides ?? NO_SIDES;
  // The open side, in the address: the first, in the shop's order, until another is opened, and for one the address names
  // that the person doesn't see, as from a link kept by someone else.
  const [sideAsked, chooseSide] = useWordInAddress(SIDE_PARAM);
  const side = sides.find((each) => each.id === sideAsked) ?? sides[0] ?? null;
  // What was typed, and what is asked: the word in the address, written there once the typing has paused, trimmed. Asked
  // from the address and not from the box, so all that the address says is asked in one question.
  const [inAddress, keepInAddress] = useWordInAddress(SEARCH_PARAM);
  const [typed, setTyped] = useState(inAddress ?? "");
  const settled = useSettled(typed.trim());
  const [pageAsked, keepPage] = useWordInAddress(PAGE_PARAM);
  useEffect(() => {
    if (settled === (inAddress ?? "")) return;
    keepInAddress(settled === "" ? null : settled);
    // With it, in one go: page 3 of the new search is never asked.
    keepPage(null);
  }, [settled, inAddress, keepInAddress, keepPage]);
  const box = useRef<HTMLInputElement>(null);
  useSlashToSearch(box);
  // Asked here, in the part always on the page, and handed down as values: never by the part that shows them, which would
  // ask again at each mount on a failed read (frontend rules).
  const [orderAsked, keepOrder] = useWordInAddress(ORDER_PARAM);
  const [sizeAsked, keepSize] = useWordInAddress(SIZE_PARAM);
  const arrangement: Arrangement = {
    order: orderFrom(orderAsked),
    size: sizeFrom(sizeAsked),
  };
  const page = pageFrom(pageAsked);
  const stock = useStock(side?.id ?? null, {
    asked: inAddress ?? "",
    page,
    ...arrangement,
  });
  // What the page opens with is left out of the address, so /stock/ alone is the usual list.
  const arrange = (next: Arrangement) => {
    keepOrder(next.order === ORDER_AT_FIRST ? null : next.order);
    keepSize(next.size === SIZE_AT_FIRST ? null : String(next.size));
    keepPage(null);
  };
  const [arranging, setArranging] = useState(false);
  const arrangeButton = useRef<HTMLButtonElement>(null);
  // Until the open side's first answer: "Subiri kidogo…". The line is on the page from the start and only its words change,
  // as one that comes with its words in it often goes unsaid (offline-banner.tsx).
  const isWaiting = who.isPending || (side !== null && stock.isPending);
  // Another answer on its way, the last one's lines still showing: said, or a slow answer looks like no answer. Another
  // page of the same list, under it, by the arrow that was pressed; another list, by the search box and Panga.
  const isComing = stock.isPlaceholderData && stock.isFetching;
  const isTurning =
    isComing &&
    stock.data?.asked === (inAddress ?? "") &&
    stock.data.order === arrangement.order &&
    stock.data.size === arrangement.size;
  const searching = isComing && !isTurning;

  // The open side's own: the search box, and its products. Under the tabs, as it searches that side alone.
  const shelf =
    side === null ? null : (
      <div className="grid gap-4">
        <div role="search" className="grid gap-2">
          <div className="flex items-center gap-3">
            <Input
              ref={box}
              type="search"
              aria-label={t("search")}
              placeholder={t("search")}
              maxLength={SEARCH_MOST}
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
            />
            {/* The second kind: the list is the page's work, and this only arranges it. As tall as the box beside it. */}
            <Button
              ref={arrangeButton}
              kind="second"
              className="shrink-0"
              aria-haspopup="dialog"
              onClick={() => setArranging(true)}
            >
              {t("arrange.title")}
            </Button>
          </div>
          <p
            role="status"
            className={searching ? "text-muted-foreground" : "sr-only"}
          >
            {searching ? t("searching") : null}
          </p>
        </div>
        {/* A failed read shows its reason above the lines, not in their place: a refresh that fails keeps those last read. */}
        <ApiErrorAlert error={stock.error} />
        {stock.data ? (
          <Shelf
            side={side.name}
            rows={stock.data.rows}
            today={stock.data.today}
            // The search these lines answer, never the one on its way (CAT-3's review).
            asked={stock.data.asked}
            close={stock.data.close}
            pages={
              <Pages
                {...stock.data}
                // While another page comes, the one asked for: a second quick tap on › moves on from there. Once it is
                // here, the one the server showed, the last for a page past the end.
                at={stock.isPlaceholderData ? page : stock.data.page}
                turning={isTurning}
                onMove={(next) => keepPage(next === 1 ? null : String(next))}
              />
            }
            page={stock.data.page}
          />
        ) : null}
      </div>
    );

  return (
    <div className="grid max-w-2xl gap-6">
      <PageHeader title={t("title")} intro={t("intro")} />
      <p role="status" className={isWaiting ? "text-lg" : "sr-only"}>
        {isWaiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !mayOpenStock(who.data) ? <p>{t("notAllowed")}</p> : null}
      {side === null ? null : sides.length > 1 ? (
        <Tabs
          label={t("title")}
          value={side.id}
          onChange={(next) => {
            chooseSide(next);
            keepPage(null);
          }}
          sections={sides.map((each) => ({
            value: each.id,
            label: each.name,
            // Only the open side's is drawn, as only its stock is asked. What was typed is kept by the page, so nothing
            // is lost when another side opens.
            content: each.id === side.id ? shelf : null,
          }))}
        />
      ) : (
        <section className="grid gap-4">
          <h2 className="text-xl font-semibold">{side.name}</h2>
          {shelf}
        </section>
      )}
      {arranging ? (
        <ArrangeSheet
          now={arrangement}
          onShow={(next) => {
            arrange(next);
            setArranging(false);
          }}
          onClose={() => setArranging(false)}
          finalFocus={() => arrangeButton.current}
        />
      ) : null}
    </div>
  );
}

/** One side's products, a line each, with the way to the next page under them; or why there are none. */
function Shelf({
  side,
  rows,
  today,
  asked,
  close,
  page,
  pages,
}: {
  side: string;
  rows: StockRow[];
  /** The shop's today, as the server counts it. */
  today: string;
  /** The search these lines answer, "" for none. */
  asked: string;
  /** Nothing held the search, and these only come close. */
  close: boolean;
  /** Which page these are. */
  page: number;
  /** The line under the list: which products these are, and ‹ ›. */
  pages: ReactNode;
}) {
  const t = useTranslations("stockPage");
  const list = useRef<HTMLUListElement>(null);
  // Another page came: its first line into sight, if it is above the screen. › stands under the last line, so a long page
  // would otherwise open at its end. The keyboard stays on the arrow, for the next press.
  const shown = useRef(page);
  useEffect(() => {
    if (shown.current === page) return;
    shown.current = page;
    list.current?.firstElementChild?.scrollIntoView({ block: "nearest" });
  }, [page]);
  if (rows.length === 0)
    return (
      <p>{asked === "" ? t("none.all") : t("none.found", { typed: asked })}</p>
    );
  return (
    <>
      {close ? <p>{t("close", { typed: asked })}</p> : null}
      <Card className="py-0">
        {/* role="list" written out: Safari with VoiceOver stops calling a <ul> a list once its bullets are styled away. */}
        <ul
          ref={list}
          role="list"
          aria-label={t("listLabel", { side })}
          className="divide-y divide-border"
        >
          {rows.map((row) => (
            <li
              key={row.id}
              // The name takes the room the number leaves; a long number, "mifuko 26 + kilo 35.5", takes half the line at
              // most, on two rows, so a phone never scrolls sideways.
              // scroll-mt: brought into sight, it stops under the row of tabs, which stays at the screen's top.
              className="grid scroll-mt-20 grid-cols-[minmax(0,1fr)_fit-content(50%)] gap-x-4 gap-y-1 px-4 py-3"
            >
              <Line row={row} today={today} />
            </li>
          ))}
        </ul>
      </Card>
      {pages}
    </>
  );
}

/** "1–20 kati ya 45", and ‹ › once there is more than one page. */
function Pages({
  rows,
  count,
  page,
  pages,
  size,
  at,
  turning,
  onMove,
}: Pick<StockPage, "rows" | "count" | "page" | "pages" | "size"> & {
  /** The page the arrows move from. */
  at: number;
  /** The page asked for is on its way. */
  turning: boolean;
  onMove: (page: number) => void;
}) {
  const t = useTranslations("stockPage.pages");
  const loginWords = useTranslations("login");
  const first = (page - 1) * size + 1;
  return (
    <nav aria-label={t("label")} className="flex items-center gap-3">
      {/* Said as the page changes. */}
      <p aria-live="polite" className="mr-auto">
        {turning
          ? loginWords("waiting")
          : t("range", { first, last: first + rows.length - 1, count })}
      </p>
      {pages > 1 ? (
        <>
          <ArrowButton
            to="before"
            name={t("before")}
            disabled={at <= 1}
            onPress={() => onMove(at - 1)}
          />
          <ArrowButton
            to="after"
            name={t("after")}
            disabled={at >= pages}
            onPress={() => onMove(at + 1)}
          />
        </>
      ) : null}
    </nav>
  );
}

/** "Ivermectin 1% 50 ml  chupa 28", then what else there is to say of it. The spaces between the parts are for a screen
 * reader, which may run two parts with none into one word. */
function Line({ row, today }: { row: StockRow; today: string }) {
  const t = useTranslations("stockPage");
  const words = useTranslations();
  const lots = useLotWords(today);
  const left = new Decimal(row.quantity);
  const expiry = lots(row);
  return (
    <>
      <span className="break-words">{row.name}</span>{" "}
      <span className="text-right font-semibold tabular-nums">
        {left.eq("0") ? t("nothing") : stockText(left, row, row.units, words)}
      </span>
      {expiry === null ? null : (
        <Note alarming={expiry.gone}>{expiry.words}</Note>
      )}
      {left.lt("0") ? <Note alarming>{t("belowZero")}</Note> : null}
      {row.sold_here ? null : <Note>{t("notSold")}</Note>}
    </>
  );
}

/** A line under the product's name, in the pale grey; in red for what someone must look into, whose words say it too. */
function Note({
  alarming = false,
  children,
}: {
  alarming?: boolean;
  children: ReactNode;
}) {
  return (
    <>
      {" "}
      <span
        className={
          alarming
            ? "col-span-2 text-destructive"
            : "col-span-2 text-muted-foreground"
        }
      >
        {children}
      </span>
    </>
  );
}

/** When the first of a product's lots expires, "bechi 2, ya kwanza inaisha 18/01/2027", and whether that day has gone by;
 * null for a product without lots, or with none left. A lot is good up to the day printed on its box, that day too. */
function useLotWords(today: string) {
  const t = useTranslations("stockPage.lots");
  return ({ lots, first_expiry: day }: StockRow) => {
    if (lots === 0) return null;
    if (day === null) return { words: t("unknown", { lots }), gone: false };
    if (day === today) return { words: t("endsToday", { lots }), gone: false };
    // Two days as text, year first, compare as days do.
    const gone = day < today;
    return {
      words: t(gone ? "ended" : "ends", { lots, day: formatDay(day) }),
      gone,
    };
  };
}
