// stock-screen.tsx — Mzigo, what is left of each product on a side, as Jack chose it (STK-10, 24 Dec 2026):
//
//   ←  Mzigo
//      Kilichobaki dukani sasa.
//   [ Zinazokaribia kuisha muda: 3     › ]
//   [ Dawa ]  Vyakula
//   [ Tafuta bidhaa  ]  [ Panga ]
//   Albendazole 2.5% 1 L         chupa 10
//   inaisha 07/05/2028
//   Cypermethrin pour-on 500 ml  Hakuna
//   Ivermectin 1% 50 ml          chupa 28
//   bechi 2, ya kwanza inaisha 18/01/2027
//   1–20 kati ya 45           [ ‹ ]  [ › ]
//   Laptop ya Dawa: imetuma 12:05
//
// Baba is at home, and reads what is on the shelves. A tab per side he sees; someone of one side has no tabs, only its
// name. Each number is in the shop's own words, as Uza says it, and a number below zero says what it means
// (what-is-left.tsx). A tap on a line opens the product's own page, with its lots (product-stock-page.tsx).
//
// The search asks the server once the typing pauses, on the open side alone, by Bidhaa's own rules (products-screen.tsx).
// Panga opens a sheet with the order and how many to show (arrange-sheet.tsx), and ‹ › move from page to page. All of it
// is in the address, so the back arrow finds the list as it was; a new search, side, order or size starts at page 1, as
// page 3 of one list says nothing of another's.
//
// The button on top says how many lots expire soon, and opens their page (expiring-page.tsx, STK-11). Above the tabs, as
// it counts every side the person sees, whichever is open. It asks what that page asks, so the two never say two numbers;
// until the answer comes, or when it never does, it says none, as a 0 would tell Baba that nothing expires.
//
// A sale still on a laptop is not taken off these numbers yet, so under them the page says when each laptop of the open
// side last sent (last-sent.tsx), and asks for all of it again every minute (ask-again.ts), as Mauzo does.
//
// An office screen: it asks the server through the store of server answers (rule 5), and needs the internet, which the
// office area says while it is gone. The server keeps the stock to the sides the person works on.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { ChevronRight } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { useAskedEveryMinute, useKeptError } from "@/api/ask-again";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { ArrowButton } from "@/components/arrow-button";
import { Button, ButtonLink } from "@/components/design/button";
import { Card } from "@/components/design/card";
import { Input } from "@/components/design/input";
import { PageHeader } from "@/components/design/page-header";
import { Tabs } from "@/components/design/tabs";
import { TextLink } from "@/components/design/text-link";
import { useSearchInAddress } from "@/components/search-in-address";
import { useSlashToSearch } from "@/components/search-key";
import { useWordInAddress } from "@/components/tab-in-address";
import { LastSent } from "@/features/devices/last-sent";
import {
  homeOf,
  type SideKeys,
  useWhoIsHere,
} from "@/features/people/who-is-here";

import { ArrangeSheet } from "./arrange-sheet";
import {
  type Arrangement,
  EXPIRING_PAGE,
  mayOpenStock,
  ORDER_AT_FIRST,
  ORDER_PARAM,
  orderFrom,
  PAGE_PARAM,
  pageFrom,
  productStockPage,
  SEARCH_MOST,
  SEARCH_PARAM,
  SIDE_PARAM,
  SIZE_AT_FIRST,
  SIZE_PARAM,
  sizeFrom,
  STOCK,
  type StockPage,
  type StockRow,
  useExpiring,
  useStock,
} from "./stock";
import {
  BelowZero,
  NUMBER,
  Note,
  useLeftWords,
  useLotWords,
} from "./what-is-left";

const NO_SIDES: SideKeys[] = [];

export function StockScreen() {
  const t = useTranslations("stockPage");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  const sides = who.data?.permissions.sides ?? NO_SIDES;
  const timezone = who.data?.shop.timezone;
  // The open side, in the address: the first, in the shop's order, until another is opened, and for one the address names
  // that the person doesn't see, as from a link kept by someone else.
  const [sideAsked, chooseSide] = useWordInAddress(SIDE_PARAM);
  const side = sides.find((each) => each.id === sideAsked) ?? sides[0] ?? null;
  // What was typed, and what is asked: the word in the address, written there once the typing has paused, trimmed, or at a
  // tap (search-in-address.ts). Asked from the address and not from the box, so all that the address says is asked in one
  // question; and a new search starts at page 1 in the same go, so page 3 of it is never asked.
  const [pageAsked, keepPage] = useWordInAddress(PAGE_PARAM);
  const { typed, type, asked, settleNow } = useSearchInAddress(SEARCH_PARAM, {
    most: SEARCH_MOST,
    onNew: () => keepPage(null),
  });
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
    asked,
    page,
    ...arrangement,
  });
  // How many lots expire soon, for the button on top. Its failure says nothing here: the shelf is what the page is for,
  // and the button still leads to the page that says why.
  const expiring = useExpiring(side !== null);
  useAskedEveryMinute(STOCK, side !== null);
  // The reason stays while the question it was given to is asked again by the clock, each minute. Asked again by a press
  // on › (`presses`), it counts as a new question: the reason goes, and the page says it is waiting.
  const [presses, setPresses] = useState(0);
  const error = useKeptError(
    stock.error,
    // Asked, or waiting for the network to be asked.
    stock.fetchStatus !== "idle",
    JSON.stringify([side?.id, asked, arrangement, page, presses]),
  );
  // The last lines the server gave. The store lends them while another answer comes, but takes them away once it fails:
  // a page that can't be read would take the list and both arrows with it, and leave no way back. So the page keeps them.
  const own = stock.isPlaceholderData ? undefined : stock.data;
  const [last, setLast] = useState(own);
  if (own !== undefined && own !== last) setLast(own);
  const isOfThisList = (
    lines: Pick<StockPage, "size"> & {
      side: string;
      asked: string;
      order: Arrangement["order"];
    },
  ) =>
    lines.side === side?.id &&
    lines.asked === asked &&
    lines.order === arrangement.order &&
    lines.size === arrangement.size;
  // Under a reason, only lines of the list that was asked for: what one search found, under why another failed, would be
  // read as its answer.
  const shown =
    error === null
      ? stock.data
      : (own ?? (last !== undefined && isOfThisList(last) ? last : undefined));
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
  const isWaiting =
    who.isPending || (side !== null && stock.isPending && error === null);
  // Another answer on its way, the last one's lines still showing: said, or a slow answer looks like no answer. Another
  // page of the same list, under it, by the arrow that was pressed; another list, by the search box and Panga.
  const isComing =
    stock.isPlaceholderData && stock.isFetching && error === null;
  const isTurning = isComing && shown !== undefined && isOfThisList(shown);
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
              onChange={(event) => type(event.target.value)}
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
        <ApiErrorAlert error={error} />
        {shown && timezone !== undefined ? (
          <Shelf
            side={side.name}
            rows={shown.rows}
            today={shown.today}
            // The search these lines answer, never the one on its way (CAT-3's review).
            asked={shown.asked}
            close={shown.close}
            pages={
              <Pages
                {...shown}
                // While another page comes, the one asked for: a second quick tap on › moves on from there. Else the one
                // on show: the last for a page past the end, and the one before for a page that couldn't be read.
                at={
                  stock.isPlaceholderData && error === null ? page : shown.page
                }
                turning={isTurning}
                onMove={(next) => {
                  // The arrows belong to the lines on show. Once another search is typed, a tap here only starts that one
                  // (settleNow), at its first page.
                  if (typed.trim() !== shown.asked) return;
                  keepPage(next === 1 ? null : String(next));
                  if (next !== page) return;
                  // The page that couldn't be read: the address names it already, so it is asked for again by hand.
                  setPresses(presses + 1);
                  void stock.refetch({ cancelRefetch: false });
                }}
              />
            }
            page={shown.page}
            sent={
              <LastSent
                laptops={shown.laptops}
                sides={[side]}
                today={shown.today}
                timezone={timezone}
              />
            }
          />
        ) : null}
      </div>
    );

  return (
    // A tap writes a search still in its pause first, or the page it opens would be thrown away (search-in-address.ts).
    <div className="grid max-w-2xl gap-6" onClickCapture={settleNow}>
      {/* Opened from outside the app, the arrow leads to the person's own home: a seller at the laptop came from the PIN
          screen's welcome, not from the office's. */}
      <PageHeader
        title={t("title")}
        intro={t("intro")}
        fallback={who.data ? homeOf(who.data) : undefined}
      />
      <p role="status" className={isWaiting ? "text-lg" : "sr-only"}>
        {isWaiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !mayOpenStock(who.data) ? <p>{t("notAllowed")}</p> : null}
      {side === null ? null : (
        <ButtonLink
          href={EXPIRING_PAGE}
          kind="second"
          size="normal"
          // May take two lines, as Mauzo's period buttons: with a long number, in the second font, one line is wider than
          // a small phone, and the whole page would slide sideways.
          className="h-auto min-h-(--control-normal) justify-between py-1 text-left whitespace-normal"
        >
          {expiring.data
            ? t("expiring.button", { count: expiring.data.count })
            : t("expiring.title")}
          <ChevronRight aria-hidden />
        </ButtonLink>
      )}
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
  sent,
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
  /** When the side's laptops last sent. Only with numbers it explains, so never with an empty list. */
  sent: ReactNode;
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
              // relative: the name's link stretches over its whole line.
              // scroll-mt: brought into sight, it stops under the row of tabs, which stays at the screen's top.
              className="relative grid scroll-mt-20 grid-cols-[minmax(0,1fr)_fit-content(50%)] gap-x-4 gap-y-1 px-4 py-3"
            >
              <Line row={row} today={today} />
            </li>
          ))}
        </ul>
      </Card>
      {pages}
      {sent}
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

/** "Ivermectin 1% 50 ml  chupa 28", then what else there is to say of it; the whole line opens the product's own page.
 * The spaces between the parts are for a screen reader, which may run two parts with none into one word. */
function Line({ row, today }: { row: StockRow; today: string }) {
  const t = useTranslations("stockPage");
  const left = useLeftWords();
  const expiry = useLotWords(today)(row.lots, row.first_expiry);
  return (
    <>
      <TextLink
        href={productStockPage(row.id)}
        // Stretched over its whole line, so a finger on the number opens it too. justify-self-start: the keyboard's ring
        // goes around the words, not the whole column (sales-screen.tsx).
        className="justify-self-start break-words after:absolute after:inset-0"
      >
        {row.name}
      </TextLink>{" "}
      <span className={`${NUMBER} font-semibold`}>
        {left(row.quantity, row)}
      </span>
      {expiry === null ? null : (
        <Note alarming={expiry.gone}>{expiry.words}</Note>
      )}
      <BelowZero quantity={row.quantity} />
      {row.sold_here ? null : <Note>{t("notSold")}</Note>}
    </>
  );
}
