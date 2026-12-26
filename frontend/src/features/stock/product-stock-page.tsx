// product-stock-page.tsx — one product's own page on Mzigo, opened by tapping its line (STK-10), as Jack chose it
// (24 Dec 2026):
//
//   ←  Ivermectin 1% 50 ml               ←  Chumvi ya madini
//
//   Dawa                  chupa 28       Dawa              vipande 36
//   Bechi                                Vyakula           vipande 41
//   IVM-014                chupa 8       Jumla             vipande 77
//   inaisha 18/01/2027
//   IVM-021               chupa 20       Bei na taarifa zake
//   inaisha 28/01/2028
//
//   Bei na taarifa zake
//
// For the box in someone's hand: two boxes of one medicine can end a year apart, and the list has room for the first date
// only. The lots stand as the server orders them, the first to end on top, as they should leave the shelf, and one whose
// date nobody could read last. Each side has its own lots, under its own number, as they stand on its own shelf.
//
// The total is the server's, of the sides the person sees and no other: Asha is never told, by a sum, what Vyakula holds.
// The page adds nothing up (ADR-0024). For one side there is no total, as the side's number is it.
//
// At /stock/view/?id=…, as the app has no [id] pages (ADR-0016): the page around it reads the id from the address. A
// product on no side the person sees is "not found", as another shop's is. The link at the foot leads to the product's
// page on Bidhaa, with its prices, and is left out where Bidhaa would say "not found": the server knows (`on_bidhaa`).
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { useId } from "react";
import { useTranslations } from "use-intl";

import { useAskedEveryMinute, useKeptError } from "@/api/ask-again";
import { ApiRefusal } from "@/api/refusal";
import { ApiErrorAlert } from "@/components/api-error-alert";
import { Card } from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { TextLink } from "@/components/design/text-link";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { productPage } from "@/features/products/products";

import {
  mayOpenStock,
  type ProductStock,
  type SideStock,
  STOCK,
  STOCK_PAGE,
  useProductStock,
} from "./stock";
import {
  BelowZero,
  NUMBER,
  Note,
  useLeftWords,
  useLotWords,
} from "./what-is-left";

export function ProductStockScreen({ id }: { id: string | null }) {
  const t = useTranslations("stockPage");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Someone who works on no side is told so, and nothing is asked for them, as on the list.
  const may = who.data !== undefined && mayOpenStock(who.data);
  const stock = useProductStock(id, may);
  // As the list: a page left open beside the shelf, while someone counts the boxes, must not keep an old number.
  useAskedEveryMinute(STOCK, may && id !== null);
  const error = useKeptError(stock.error, stock.fetchStatus !== "idle", id);
  // "Not found", of a product read a minute ago: one stopped, whose last bottles have just gone. Then the numbers go too,
  // as "chupa 1" under "Hakijapatikana" would say both at once. After any other failure they stay, as those last read.
  const gone = error instanceof ApiRefusal && error.status === 404;
  const product = gone ? undefined : stock.data;
  const waiting =
    who.isPending || (id !== null && may && stock.isPending && error === null);

  return (
    <div className="grid max-w-2xl gap-6">
      {/* Until the product comes, or when it was not found, "Mzigo": an address's id is no name anybody knows. */}
      <PageHeader
        title={product ? product.name : t("title")}
        fallback={STOCK_PAGE}
      />
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {who.data && !may ? <p>{t("notAllowed")}</p> : null}
      {may && id === null ? <p>{t("page.none")}</p> : null}
      {/* A failed read above the numbers, not in their place: a refresh that fails keeps those last read. */}
      <ApiErrorAlert error={error} />
      {may && product ? (
        <>
          <Sides product={product} />
          {product.on_bidhaa ? (
            <p>
              <TextLink href={productPage(product.id)}>
                {t("page.toProduct")}
              </TextLink>
            </p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

/** What each side holds, a side after the other, and the total of them once there is more than one. */
function Sides({ product }: { product: ProductStock }) {
  const t = useTranslations("stockPage");
  const left = useLeftWords();
  return (
    <Card className="gap-0 py-0">
      {/* role="list" written out: Safari with VoiceOver stops calling a <ul> a list once its bullets are styled away. */}
      <ul
        role="list"
        aria-label={t("page.sidesLabel")}
        className="divide-y divide-border"
      >
        {product.sides.map((side) => (
          <li key={side.id} className={`${ROW} px-4 py-3`}>
            <OnSide side={side} product={product} />
          </li>
        ))}
      </ul>
      {product.sides.length > 1 ? (
        <p
          className={`${ROW} border-t border-border px-4 py-3 text-xl font-semibold`}
        >
          <span>{t("page.total")}</span>{" "}
          <span className={NUMBER}>{left(product.quantity, product)}</span>
        </p>
      ) : null}
    </Card>
  );
}

/** A name, then its number, which takes two thirds of the line at most, as a side's name and a lot's number are short; so
 * the page never scrolls sideways. */
const ROW = "grid grid-cols-[minmax(0,1fr)_fit-content(66%)] gap-x-4 gap-y-1";

/** "Dawa  chupa 28", what else there is to say of it, and its lots under it. */
function OnSide({ side, product }: { side: SideStock; product: ProductStock }) {
  const t = useTranslations("stockPage");
  const left = useLeftWords();
  const lotWords = useLotWords(product.today);
  const headingId = useId();
  return (
    <>
      <span className="text-lg font-semibold break-words">{side.name}</span>{" "}
      <span className={`${NUMBER} text-lg font-semibold`}>
        {left(side.quantity, product)}
      </span>
      <BelowZero quantity={side.quantity} />
      {side.sold_here ? null : <Note>{t("notSold")}</Note>}
      {side.lots.length === 0 ? null : (
        <div className="col-span-2 mt-2 grid gap-1">
          {" "}
          {/* "Bechi" to the eye, as the side's name stands right above it; "Bechi za Dawa" to a screen reader, whose
              list of headings has nothing above it. */}
          <h2 id={headingId} className="text-muted-foreground">
            <span aria-hidden="true">{t("page.lots")}</span>
            <span className="sr-only">
              {t("page.lotsOf", { side: side.name })}
            </span>
          </h2>{" "}
          <ul
            role="list"
            aria-labelledby={headingId}
            className="divide-y divide-border"
          >
            {side.lots.map((lot) => {
              // One lot, said as the list says a product's only one: "inaisha 18/01/2027".
              const ends = lotWords(1, lot.expiry_date);
              return (
                <li key={lot.id} className={`${ROW} py-2`}>
                  {/* As printed on the box, which may be long and has no space to break at. */}
                  <span className="break-all">{lot.lot_number}</span>{" "}
                  <span className={NUMBER}>{left(lot.quantity, product)}</span>
                  {ends === null ? null : (
                    <Note alarming={ends.gone}>{ends.words}</Note>
                  )}
                  <BelowZero quantity={lot.quantity} />
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </>
  );
}
