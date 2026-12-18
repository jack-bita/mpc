// product-page.tsx — one product's own page, opened by a tap on its box's name on Bidhaa, or by Bidhaa mpya's Hifadhi
// (CAT-4, 03 §5.10), as Jack pictured it (5 Dec 2026):
//
//   ←  Pumba ya mahindi
//      pumba, bran
//   Picha
//     [the photo, or Hakuna picha]
//     [Piga picha] [Chagua picha]
//     [Ondoa picha]
//   Taarifa zake
//     Upande:             Vyakula
//     Inahesabiwa kwa:    kg
//     Lebo:               Ng'ombe
//     Bechi na tarehe:    Hapana
//     Cheti cha daktari:  Hapana
//   Vipimo na bei za leo                          [Badilisha bei] [Ongeza kipimo]
//     Mfuko 50 kg cha kwanza   TSh 65,000 · jumla 62,000 · chini 60,000   [Badilisha]
//                              Kuanzia 07/01/2030: TSh 68,000 · jumla 65,000 · chini 63,000
//     Kilo                     TSh 1,400                                 [Badilisha]
//   Bei ya kununua                                                 [Badilisha]
//     TSh 1,100 kwa kg
//   Pande                                                         [Weka upande]
//     Vyakula   Rafu 2 · Agiza ikifika kg 5                       [Badilisha]
//   [Acha kuuza]
//
// At /products/view/?id=…, as the app has no [id] pages (ADR-0016): the page around it reads the id from the address.
// Opened by Bidhaa mpya's Hifadhi, it shows the line that form left, "Pumba ya mahindi imeongezwa." (page-news.ts), above
// its details, with the keyboard on it, as a worker's page does after Ongeza (UI-11).
// Badilisha (CAT-9), on Taarifa zake's heading row, opens the product's fields and Lebo on a page of their own
// (edit-product-screen.tsx), and lands back here with its line: only while it is sold, and only for someone the server
// says may change it (`may_change`: product.manage on every side it is sold on, which the screen can't tell alone, as
// it sees only the person's own sides). Acha kuuza, at the page's foot, and Rudisha, under Haiuzwi tena at its top
// once it is stopped, each ask why in a Sheet, and the page stays, with the line that says what happened
// (product-status.tsx; Jack: A).
// Ongeza kipimo, on Vipimo's heading row, adds a kipimo with its price from today in a Sheet, and each kipimo's own
// Badilisha changes its words, makes it the counter's first pick, or stops it; a stopped one shows under Vilivyoachwa,
// its Badilisha bringing it back (unit-sheets.tsx, CAT-11).
// Badilisha bei, on Vipimo's heading row, sets new prices for its vipimo from one day in one Sheet, and each kipimo
// shows its prices still to come under today's, "Kuanzia 07/01/2030: …", nearest day first (price-sheet.tsx, CAT-5).
// Pande lists the product's row on each side the person sees, its shelf and when to buy more, switched off ones as
// Haiuzwi hapa; Weka upande puts it on one more side, and each side's Badilisha changes its row (side-sheets.tsx);
// an Ondoa that takes it off the last side the person sees moves them to Bidhaa, with its line (CAT-11's review).
// Picha (CAT-8), at the top, above Taarifa zake (Jack: A): the photo, set, replaced and taken off in Sheets, by whoever
// may change it, while it is sold (product-photo.tsx).
// Every Sheet's done line shows in one place, the page's line (news-line.tsx).
// No buying price on Vipimo: Bei ya kununua is a card of its own under it, for whoever holds cost.view on every side,
// and no card at all for anyone else, with its own Sheet (buying-price.tsx, CAT-5). Opened from outside the app, the
// arrow leads to Bidhaa.
//
// An office screen: it asks the server through the store of server answers (rule 5). The server keeps it to the sides
// the product is sold on: one sold on no side the person sees is "not found", said as any refusal is.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { type ReactNode, useEffect, useId, useState } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { ButtonLink } from "@/components/design/button";
import { Card, CardContent } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { CardHeading } from "@/features/workers/card-heading";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { Decimal } from "@/lib/decimal";
import {
  formatAmount,
  formatDay,
  formatMoney,
  formatQuantity,
} from "@/lib/format";

import { Arrived, useNewsLine } from "./news-line";
import { forgetNews, peekNews } from "./page-news";
import { type SideRow, useSideSheets } from "./side-sheets";
import { BuyingPrice } from "./buying-price";
import { usePriceSheet } from "./price-sheet";
import { ProductPhoto } from "./product-photo";
import { useProductStatus } from "./product-status";
import {
  editProductPage,
  type Product,
  PRODUCTS_PAGE,
  type UnitCode,
  useProduct,
} from "./products";
import { type Unit, useUnitSheets } from "./unit-sheets";

export function ProductScreen({ id }: { id: string | null }) {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  const answer = useProduct(id);
  const waiting = who.isPending || (id !== null && answer.isPending);
  const product = answer.data;
  // The line Bidhaa mpya left as it landed here (page-news.ts), read as the page draws for a product, and again when
  // the address's id changes with the page still on the screen (the browser's back and forward), as the worker's page
  // keeps its own (worker-page.tsx): by then the note is spent, so a line never shows twice. Forgotten once the page is
  // on the screen, whoever it names.
  const [arrival, setArrival] = useState(() => ({ id, news: peekNews() }));
  if (arrival.id !== id) setArrival({ id, news: peekNews() });
  useEffect(() => forgetNews(), [id]);
  const news =
    product !== undefined && arrival.news?.product === product.id
      ? arrival.news.sentence
      : null;

  return (
    <div className="grid max-w-2xl gap-6">
      {/* Its name as the title once the server says it, and the words customers say under it, in grey, as on its box;
          until then, what the page is. */}
      <PageHeader
        title={product === undefined ? t("title") : product.name}
        intro={
          product === undefined || product.other_names.length === 0
            ? undefined
            : product.other_names.join(", ")
        }
        fallback={PRODUCTS_PAGE}
      />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* An address with no id names none: the page says so, and asks nothing. */}
      {id === null ? <p>{t("page.none")}</p> : null}
      {/* Not logged in, no network, the server's own problem; or "not found": another shop's, or sold on no side the
          person sees. A refresh that fails keeps what was last read, with the reason above it. */}
      <ApiErrorAlert error={who.error} />
      <ApiErrorAlert error={answer.error} />
      {who.data && product && !answer.isPending ? (
        <Loaded
          product={product}
          news={news}
          timezone={who.data.shop.timezone}
        />
      ) : null}
    </div>
  );
}

/** The page once the product is read: a part of its own, as its Sheets keep what they show in state of their own
 * (useProductStatus, useUnitSheets), which needs the product. */
function Loaded({
  product,
  news,
  timezone,
}: {
  product: Product;
  news: string | null;
  timezone: string;
}) {
  const line = useNewsLine();
  const status = useProductStatus(product, timezone, line);
  const units = useUnitSheets(product, line);
  const prices = usePriceSheet(product, timezone, line);
  const sides = useSideSheets(product, line);
  return (
    <>
      {news ? <Arrived sentence={news} /> : null}
      {line.element}
      {status.stopped}
      <ProductPhoto product={product} line={line} />
      <Details product={product} />
      <Units product={product} changeButton={units.changeButton}>
        {prices.button || units.addButton ? (
          // Both on the heading's row, wrapping under it on a narrow phone, as CardHeading's one button does.
          <div className="flex flex-wrap gap-2">
            {prices.button}
            {units.addButton}
          </div>
        ) : null}
      </Units>
      <BuyingPrice product={product} timezone={timezone} news={line} />
      <Sides product={product} changeButton={sides.changeButton}>
        {sides.putButton}
      </Sides>
      {status.stopButton}
      {status.sheet}
      {units.sheet}
      {prices.sheet}
      {sides.sheet}
    </>
  );
}

/** "Pumba ya mahindi imeongezwa.": on the page from its first draw, with the keyboard on it, so a screen reader says
 * it, as a status line that comes with its words in it may go unsaid (offline-banner.tsx). */

/** Taarifa zake: what the product is, as label and value pairs, which a screen reader reads as pairs; and Badilisha. */
function Details({ product }: { product: Product }) {
  const t = useTranslations("products");
  const titleId = useId();
  const yesOrNo = (yes: boolean) => (yes ? t("page.yes") : t("page.no"));
  return (
    <Card>
      <CardContent>
        <section aria-labelledby={titleId} className="grid gap-4">
          <CardHeading id={titleId} title={t("page.details")}>
            {product.may_change && product.status === "active" ? (
              // A link, as it opens a page of its own (UI-11). Normal, on the heading's row, which a big one would
              // crowd, as on a worker's page.
              <ButtonLink
                href={editProductPage(product.id)}
                kind="second"
                size="normal"
              >
                {t("change")}
              </ButtonLink>
            ) : null}
          </CardHeading>
          <dl className="grid gap-4">
            {/* The sides it is sold on that the person sees, as the shop names them, as on its box. */}
            <Pair label={t("page.sides")}>
              {product.sides.map((side) => side.name).join(", ")}
            </Pair>
            <Pair label={t("page.baseUnit")}>
              {t(`units.${product.base_unit as UnitCode}`)}
            </Pair>
            {/* Its tags, by group, then by name, as the server sends them; none yet said in a word. */}
            <Pair label={t("page.tags")}>
              {product.tags.length === 0
                ? t("page.noTags")
                : product.tags.map((tag) => tag.name).join(", ")}
            </Pair>
            <Pair label={t("page.batches")}>
              {yesOrNo(product.tracks_batches)}
            </Pair>
            <Pair label={t("page.prescription")}>
              {yesOrNo(product.prescription_only)}
            </Pair>
          </dl>
        </section>
      </CardContent>
    </Card>
  );
}

/** Vipimo na bei za leo: each way it is sold, the counter's first pick first and marked so, with today's three prices,
 * those to come under them (CAT-5), and its Badilisha; Badilisha bei and Ongeza kipimo on its heading's row
 * (`children`); then the stopped ones, Vilivyoachwa (CAT-11). */
function Units({
  product,
  changeButton,
  children,
}: {
  product: Product;
  /** A kipimo's Badilisha, or nothing for someone who may not (useUnitSheets). */
  changeButton: (unit: Unit) => ReactNode;
  children: ReactNode;
}) {
  const t = useTranslations("products");
  const titleId = useId();
  return (
    <Card>
      <CardContent>
        <section aria-labelledby={titleId} className="grid gap-4">
          <CardHeading id={titleId} title={t("page.units")}>
            {children}
          </CardHeading>
          {/* A list, so a screen reader says how many there are. role="list" written out, as on Bidhaa: Safari with
              VoiceOver stops calling a <ul> a list once its bullets are styled away. */}
          <ul role="list" className="grid gap-3">
            {product.units.map((unit) => (
              <li
                key={unit.id}
                className="grid items-center gap-1 sm:grid-cols-[12rem_1fr_auto]"
              >
                <span className="font-semibold">
                  {unit.name}
                  {unit.is_default ? " " : null}
                  {unit.is_default ? (
                    // The counter's first pick, said in words, not by a star alone.
                    <span className="ms-2 font-normal text-muted-foreground">
                      {t("unitSheet.firstMark")}
                    </span>
                  ) : null}
                </span>
                <span>
                  {unit.retail === null ? (
                    // A unit with no price today, as one priced from a later day (CAT-5): the counter can't sell it.
                    <span className="text-muted-foreground">
                      {t("noPrice")}
                    </span>
                  ) : (
                    <Prices
                      retail={unit.retail}
                      jumla={unit.jumla}
                      floor={unit.floor}
                    />
                  )}
                  {/* Its prices still to come, nearest day first (CAT-5): "Kuanzia 07/01/2030: TSh 68,000 · …". */}
                  {unit.coming.map((coming) => (
                    <span
                      key={coming.effective_from}
                      className="block text-muted-foreground"
                    >
                      {t("page.coming", {
                        day: formatDay(coming.effective_from),
                        prices: pricesLine(t, coming),
                      })}
                    </span>
                  ))}
                </span>
                <span>{changeButton(unit)}</span>
              </li>
            ))}
          </ul>
          {product.stopped_units.length === 0 ? null : (
            // Vilivyoachwa: stopped, off every counter, kept (rule 7); each Badilisha brings it back.
            <div className="grid gap-2">
              <h3 className="text-muted-foreground">
                {t("unitSheet.stoppedTitle")}
              </h3>
              <ul role="list" className="grid gap-3">
                {product.stopped_units.map((unit) => (
                  <li
                    key={unit.id}
                    className="grid items-center gap-1 sm:grid-cols-[1fr_auto]"
                  >
                    <span>{unit.name}</span>
                    <span>{changeButton(unit)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </CardContent>
    </Card>
  );
}

/** Pande: the product's row on each side the person sees, in the sides' letters' order: its shelf and when to buy more,
 * or Haiuzwi hapa once switched off; each with its Badilisha; Weka upande on the heading's row (`children`, CAT-11). */
function Sides({
  product,
  changeButton,
  children,
}: {
  product: Product;
  /** A side's Badilisha, or nothing for someone without the key there (useSideSheets). */
  changeButton: (row: SideRow) => ReactNode;
  children: ReactNode;
}) {
  const t = useTranslations("products");
  const titleId = useId();
  const unit = t(`units.${product.base_unit as UnitCode}`);
  /** "Rafu 2 · Agiza ikifika kg 5", or what the row says instead. */
  function about(row: SideRow): string {
    if (!row.sold_here) return t("sideSheet.off");
    const parts = [
      row.shelf_label === "" ? t("sideSheet.noShelf") : row.shelf_label,
    ];
    if (row.reorder_level !== null)
      parts.push(
        t("sideSheet.levelLine", {
          unit,
          level: formatQuantity(new Decimal(row.reorder_level)),
        }),
      );
    return parts.join(" · ");
  }
  return (
    <Card>
      <CardContent>
        <section aria-labelledby={titleId} className="grid gap-4">
          <CardHeading id={titleId} title={t("sideSheet.title")}>
            {children}
          </CardHeading>
          <ul role="list" className="grid gap-3">
            {product.side_rows.map((row) => (
              <li
                key={row.id}
                className="grid items-center gap-1 sm:grid-cols-[12rem_1fr_auto]"
              >
                <span className="font-semibold">{row.side_name}</span>
                <span className={row.sold_here ? "" : "text-muted-foreground"}>
                  {about(row)}
                </span>
                <span>{changeButton(row)}</span>
              </li>
            ))}
          </ul>
        </section>
      </CardContent>
    </Card>
  );
}

/** "TSh 65,000 · jumla 62,000 · chini 60,000": jumla and the floor only when the shop set them (CAT-2). Whole
 * shillings, as every price is (formatMoney refuses cents, loudly). */
function Prices({
  retail,
  jumla,
  floor,
}: {
  retail: string;
  jumla: string | null;
  floor: string | null;
}) {
  const t = useTranslations("products");
  return <>{pricesLine(t, { retail, jumla, floor })}</>;
}

/** The words of Prices, for a line that holds them among others, as a price to come (CAT-5). */
function pricesLine(
  t: ReturnType<typeof useTranslations<"products">>,
  {
    retail,
    jumla,
    floor,
  }: { retail: string; jumla: string | null; floor: string | null },
): string {
  const parts = [formatMoney(new Decimal(retail))];
  if (jumla !== null)
    parts.push(t("page.jumla", { amount: formatAmount(new Decimal(jumla)) }));
  if (floor !== null)
    parts.push(t("page.floor", { amount: formatAmount(new Decimal(floor)) }));
  return parts.join(" · ");
}

function Pair({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-semibold">{children}</dd>
    </div>
  );
}
