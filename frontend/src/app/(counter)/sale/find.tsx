// find.tsx — the Uza screen's search (SALE-3): the box, and what it found, each product with its stock on this side
// and each of its vipimo at today's price. The search itself is CAT-7's, on the laptop (search.ts); this owns the
// order the screen asks in, what it shows, and which kipimo can be picked: one sold on this side with a price today.
// A tap on it adds it; a scan of its own code, a code and an Enter, adds it at once.
//
// Asha types "pum": Pumba shows "Mzigo: mifuko 26 + kilo 35.5", its Mfuko 50 kg at 65,000 and its Kilo at 1,400.
// The screen asks once the typing pauses (useSettled), as Bidhaa does: a code first, as a scanner types one and an
// Enter (findByBarcode), and only when no product or kipimo holds it, the words (findProducts). A close answer says
// so, "Zinazokaribia", so a seller never takes Pamba for the Pumba asked for (CAT-3, CAT-7).
//
// "use client": it asks use-intl for words, keeps what is typed, and reads the laptop's database, in the browser.
"use client";

import { useLiveQuery } from "dexie-react-hooks";
import { type RefObject, useEffect, useMemo, useState } from "react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/design/button";
import { Input } from "@/components/design/input";
import { useSlashToSearch } from "@/components/search-key";
import { useSettled } from "@/components/use-settled";
import { useThisDevice } from "@/features/devices/this-device";
import { Decimal } from "@/lib/decimal";
import { formatMoney, formatStock } from "@/lib/format";
import type { UnitCode } from "@/lib/units";
import type { ProductRow } from "@/offline/db";
import { shopDayNow, useSides } from "@/offline/reference";
import { findByBarcode, findProducts } from "@/offline/search";
import { baseWords, stockUnits } from "@/offline/stock";
import { useShopDatabase } from "@/offline/this-shop";
import { useProductSearch } from "@/offline/use-product-search";

import {
  type FoundProduct,
  type FoundSize,
  readFound,
  useFound,
} from "./found";

/** The longest text the box takes: a product's name and a word or two more, or the longest barcode. */
const TYPED_MOST = 100;

/** What a settled text found: the products, best first, whether they only come close, and the text they answer. */
interface Answer {
  asked: string;
  products: ProductRow[];
  close: boolean;
}

/** Whether a kipimo can go on this sale: sold on this side, with a price today. */
export function canAdd(item: FoundProduct, size: FoundSize): boolean {
  return item.onThisSide && size.price !== undefined;
}

export function FindProducts({
  box,
  onPick,
}: {
  /** The search box, the screen's, so the keyboard can come back to it from a line (`/`, Enter, a cleared sale). */
  box: RefObject<HTMLInputElement | null>;
  /** A kipimo picked: a tap or Enter on its row, or a scan of its code. Only one that `canAdd`. */
  onPick: (item: FoundProduct, size: FoundSize) => void;
}) {
  const t = useTranslations("sale.find");
  const db = useShopDatabase();
  const search = useProductSearch();
  const [typed, setTyped] = useState("");
  const asked = useSettled(typed.trim());

  // Ready to type as the screen opens, and `/` brings the keyboard back from anywhere on it (keyboard first, 03 §14).
  useSlashToSearch(box);
  useEffect(() => box.current?.focus(), [box]);

  // A code first: read through the drawers' own indexes, so a scan never waits on the word index (CAT-7). Live, and
  // with the text it answers, so a hit for the last text is never shown under the next.
  const scanned = useLiveQuery(
    async () => ({
      asked,
      hits: db === null || asked === "" ? [] : await findByBarcode(db, asked),
    }),
    [db, asked],
  );

  const answer = useMemo<Answer | undefined>(() => {
    if (asked === "") return { asked, products: [], close: false };
    if (scanned?.asked !== asked || search === undefined) return undefined;
    if (scanned.hits.length > 0) {
      // A product once, though two of its vipimo share the code: the seller picks the size below it.
      const seen = new Set<string>();
      const products = scanned.hits
        .map((hit) => hit.product)
        .filter((item) => !seen.has(item.id) && seen.add(item.id));
      return { asked, products, close: false };
    }
    // `often` is left empty: no sale is kept on the laptop before SALE-4, which fills it.
    return { asked, ...findProducts(search, asked) };
  }, [asked, scanned, search]);

  const found = useFound(answer?.products);

  // A scan of a kipimo's code adds it at once, and empties the box for the next scan, as a supermarket's till does
  // (CAT-7's note). A scanner types the code and an Enter, so the Enter asks: the code read afresh, never the list on
  // show, which may still answer the last text. Only a code that names one kipimo alone, the bag's code being the bag;
  // a product's own code, or two hits, leave the list for the seller to pick the size. One that can't go on the sale
  // (another side's, or no price) stays on show, saying why.
  const device = useThisDevice();
  async function scan() {
    const code = typed.trim();
    if (db === null || device === null) return;
    // The day read now, never the hook's: a scan may come before the screen's first read is done.
    const [hits, day] = await Promise.all([
      findByBarcode(db, code),
      shopDayNow(db, device.shop.timezone),
    ]);
    const [only] = hits;
    if (hits.length !== 1 || !only?.sellingUnit) return;
    const unit = only.sellingUnit;
    const [item] = await readFound(db, [only.product], device.homeSide.id, day);
    const size = item?.sizes.find((one) => one.unit.id === unit.id);
    if (item === undefined || size === undefined || !canAdd(item, size)) return;
    onPick(item, size);
    setTyped("");
  }

  return (
    <div className="grid gap-4">
      <div role="search" className="grid max-w-xl gap-2">
        <Input
          ref={box}
          type="search"
          aria-label={t("search")}
          placeholder={t("search")}
          maxLength={TYPED_MOST}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            // Enter in a search box sends no form here; the scan is the screen's own.
            event.preventDefault();
            void scan();
          }}
        />
        {/* On the page from the start, only its words change, so a screen reader says them (alert.tsx). The index is
            built once the screen opens: a moment, longer on a slow laptop with many products (CAT-7). */}
        <p
          role="status"
          className={search === undefined ? "text-muted-foreground" : "sr-only"}
        >
          {search === undefined ? t("preparing") : null}
        </p>
      </div>
      {answer && answer.asked !== "" && found ? (
        <FoundList answer={answer} found={found} onPick={onPick} />
      ) : null}
    </div>
  );
}

/** What a search found, or that it found nothing. */
function FoundList({
  answer,
  found,
  onPick,
}: {
  answer: Answer;
  found: FoundProduct[];
  onPick: (item: FoundProduct, size: FoundSize) => void;
}) {
  const t = useTranslations("sale.find");
  if (found.length === 0)
    return <p className="text-lg">{t("none", { typed: answer.asked })}</p>;
  return (
    <div className="grid gap-2">
      {answer.close ? (
        <p className="text-lg">{t("close", { typed: answer.asked })}</p>
      ) : null}
      <ul aria-label={t("found")} className="grid gap-3">
        {found.map((item) => (
          <FoundItem key={item.product.id} item={item} onPick={onPick} />
        ))}
      </ul>
    </div>
  );
}

/** One product: its name and stock, where it is sold if not here, and each kipimo with today's price. */
function FoundItem({
  item,
  onPick,
}: {
  item: FoundProduct;
  onPick: (item: FoundProduct, size: FoundSize) => void;
}) {
  const t = useTranslations("sale.find");
  const words = useTranslations();
  const sides = useSides();
  const { product } = item;

  // "mifuko 26 + kilo 35.5": in its vipimo, biggest first, the base unit's words from the books (STK-2).
  const stock = formatStock(
    item.stock,
    stockUnits(item.sizes.map((size) => size.unit)),
    baseWords(product.base_unit as UnitCode, words),
    (part) => words("stock.part", part),
  );
  // The sides it is sold on, by name, in the shop's order; none known yet while the sides are read.
  const soldOn = (sides ?? [])
    .filter((side) => item.sides.includes(side.id))
    .map((side) => side.name)
    .join(", ");

  return (
    <li
      aria-label={product.name}
      className="grid gap-2 rounded-lg border border-border p-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="text-lg font-semibold">{product.name}</p>
        <p>{t("stock", { stock })}</p>
      </div>
      {item.onThisSide ? null : (
        <p className="text-muted-foreground">
          {soldOn === "" ? t("notSoldHere") : t("soldOn", { sides: soldOn })}
        </p>
      )}
      <ul className="grid gap-1">
        {item.sizes.map((size) => {
          const { unit, price } = size;
          const words = (
            <>
              <span>{unit.name}</span>
              <span
                className={price ? "tabular-nums" : "text-muted-foreground"}
              >
                {price ? formatMoney(new Decimal(price.retail)) : t("noPrice")}
              </span>
            </>
          );
          // A kipimo that can go on the sale is a button, a big one for a finger; one that can't is words only, so a
          // tap does nothing that looks like a sale.
          return (
            <li key={unit.id}>
              {canAdd(item, size) ? (
                <Button
                  kind="second"
                  className="w-full justify-between"
                  onClick={() => onPick(item, size)}
                >
                  {words}
                </Button>
              ) : (
                <p className="flex justify-between gap-4 px-4">{words}</p>
              )}
            </li>
          );
        })}
      </ul>
    </li>
  );
}
