// find.tsx — the Uza screen's search (SALE-3): the box, and what it found, each product with its stock on this side
// and each of its vipimo at today's price. The search itself is CAT-7's, on the laptop (search.ts); this owns the
// order the screen asks in, what it shows, and which kipimo can be picked: one sold on this side with a price today.
// A tap on it adds it, or the keyboard: ↓ to it and Enter; a scan of its own code, a code and an Enter, adds it at
// once. Esc empties the box; Enter on an empty box hands on to the cash.
//
// Asha types "pum": Pumba shows "Mzigo: mifuko 26 + kilo 35.5", its Mfuko 50 kg at 65,000 and its Kilo at 1,400.
// The screen asks once the typing pauses (useSettled), as Bidhaa does: a code first, as a scanner types one and an
// Enter (findByBarcode), and only when no product or kipimo holds it, the words (findProducts), what this laptop sells
// often first (useSoldOften, SALE-16). A close answer says
// so, "Zinazokaribia", so a seller never takes Pamba for the Pumba asked for (CAT-3, CAT-7).
//
// "use client": it asks use-intl for words, keeps what is typed, and reads the laptop's database, in the browser.
"use client";

import { useLiveQuery } from "dexie-react-hooks";
import {
  type KeyboardEvent,
  type RefObject,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/design/button";
import { Input } from "@/components/design/input";
import { useSlashToSearch } from "@/components/search-key";
import { useSettled } from "@/components/use-settled";
import { useThisDevice } from "@/features/devices/this-device";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import type { ProductRow } from "@/offline/db";
import { useSoldOften } from "@/offline/often";
import { shopDayNow, useSides } from "@/offline/reference";
import { findByBarcode, findProducts, type SoldOften } from "@/offline/search";
import { useShopDatabase } from "@/offline/this-shop";
import { useProductSearch } from "@/offline/use-product-search";

import {
  type FoundProduct,
  type FoundSize,
  readFound,
  useFound,
} from "./found";
import { stockText } from "./stock-text";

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

/** How a kipimo reached the sale: picked by hand from the list, or scanned. */
export type PickedBy = "hand" | "scan";

/** What this laptop sells often, as it stood when `asked` was first searched for: a sale saved since, in another tab or
 * this one, counts at the next search. Taken at once, it would put the list on show in a new order while Asha's finger
 * is on its way to a size, and take the keyboard's place in it away (SALE-16's review). Undefined until the laptop's
 * first count is read. */
function useOftenAt(asked: string): SoldOften | undefined {
  const now = useSoldOften();
  const [held, setHeld] = useState<{ asked: string; often: SoldOften }>();
  // Set while drawing, as React allows for a value that follows another: the next draw comes before anything shows.
  if (now !== undefined && held?.asked !== asked)
    setHeld({ asked, often: now });
  return held?.asked === asked ? held.often : undefined;
}

/** What marks a size the keyboard can land on: one that can go on the sale (canAdd). */
const PICK = "[data-pick]";

export function FindProducts({
  box,
  typed,
  onTyped,
  onPick,
  onEnterEmpty,
}: {
  /** The search box, the screen's, so the keyboard can come back to it from a line (`/`, Enter, a cleared sale). */
  box: RefObject<HTMLInputElement | null>;
  /** What is typed in it, the screen's too: a sale kept empties it for the next customer (SALE-4). */
  typed: string;
  onTyped: (text: string) => void;
  /** A kipimo picked: by hand, a tap or Enter on its row, or by a scan of its code. Only one that `canAdd`. The screen
   * needs to know which: after a pick by hand the keyboard goes to the line's quantity, after a scan it stays here. */
  onPick: (item: FoundProduct, size: FoundSize, by: PickedBy) => void;
  /** Enter on an empty search: the sale is rung up, so the screen moves on, to the cash. */
  onEnterEmpty: () => void;
}) {
  const t = useTranslations("sale.find");
  const db = useShopDatabase();
  const search = useProductSearch();
  const asked = useSettled(typed.trim());
  const often = useOftenAt(asked);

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
    // Waited for, a moment as the screen opens: a list drawn without the count would change its order when it came, under
    // a finger on its way to a size. A scan, above, needs no order, so it never waits.
    if (often === undefined) return undefined;
    return { asked, ...findProducts(search, asked, often) };
  }, [asked, scanned, search, often]);

  // The list on show, only while it answers the text the search settled on: never a draw of the last text's under
  // the new one's words.
  const read = useFound(answer?.products);
  const found =
    read !== undefined && read.of === answer?.products ? read.found : undefined;
  // The text the list on show answers, written on it (below) for the keys to read.
  const shown =
    answer !== undefined && answer.asked !== "" && found !== undefined
      ? answer.asked
      : undefined;

  // A scan of a kipimo's code adds it at once, and empties the box for the next scan, the keyboard kept in it, as a
  // supermarket's till does (CAT-7's note). A scanner types the code and an Enter, so the Enter asks: the code read
  // afresh, never the list on show, which may still answer the last text. Only a code that names one kipimo alone,
  // the bag's code being the bag; a product's own code, or two hits, leave the list for the seller to pick the size.
  // One that can't go on the sale (another side's, or no price) stays on show, saying why.
  const device = useThisDevice();
  // One scan at a time: the code is read from the laptop's database before the box empties, and an Enter meanwhile,
  // a scanner that sends two or a seller who presses twice, would read the same code again and add a second bag.
  const scanning = useRef(false);
  async function scan(): Promise<boolean> {
    // This Enter is the running scan's twin: taken as done, so it neither adds nor moves the keyboard.
    if (scanning.current) return true;
    scanning.current = true;
    try {
      return await scanOnce();
    } finally {
      scanning.current = false;
    }
  }
  async function scanOnce(): Promise<boolean> {
    const code = typed.trim();
    if (db === null || device === null) return false;
    // The day read now, never the hook's: a scan may come before the screen's first read is done.
    const [hits, day] = await Promise.all([
      findByBarcode(db, code),
      shopDayNow(db, device.shop.timezone),
    ]);
    const [only] = hits;
    if (hits.length !== 1 || !only?.sellingUnit) return false;
    const unit = only.sellingUnit;
    const [item] = await readFound(db, [only.product], device.homeSide.id, day);
    const size = item?.sizes.find((one) => one.unit.id === unit.id);
    if (item === undefined || size === undefined || !canAdd(item, size))
      return false;
    onPick(item, size, "scan");
    onTyped("");
    return true;
  }

  // The keyboard's way through the list (keyboard first, 03 §14): ↓ from the box to the first size that can be sold,
  // ↓ and ↑ from size to size, ↑ from the first back to the box, Enter on one to add it. Only the sizes that can go on
  // the sale are stops, so no key lands on Mashudu at the Dawa counter, or on a size with no price.
  const list = useRef<HTMLDivElement>(null);
  const picks = () => [
    ...(list.current?.querySelectorAll<HTMLButtonElement>(PICK) ?? []),
  ];

  // ↓, or Enter with no scan, asks for the list of what is typed now. The list on show answers the text the search
  // settled on, a moment behind the typing (useSettled): Asha types "chumvi" over "pum" and presses ↓ at once, while
  // Pumba's sizes still show, and a second Enter would add pumba for salt (the review's find). So the keyboard goes
  // only to a list that answers the box as it is now, read from the page, never a draw's copy; before it shows, the
  // wish is kept, and the list takes the keyboard the moment it comes. More typing forgets it: that ↓ was for a word
  // left behind.
  const wantsList = useRef(false);
  const toList = useCallback(() => {
    const now = box.current?.value.trim();
    if (now === undefined || list.current?.dataset.answers !== now) {
      wantsList.current = true;
      return;
    }
    wantsList.current = false;
    list.current?.querySelector<HTMLButtonElement>(PICK)?.focus();
  }, [box]);
  useEffect(() => {
    if (wantsList.current) toList();
  }, [shown, toList]);
  const retype = (text: string) => {
    wantsList.current = false;
    onTyped(text);
  };

  function onBoxKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      // The browser's own Esc in a search box does the same, but not every browser: done here for all.
      event.preventDefault();
      retype("");
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      toList();
    } else if (event.key === "Enter") {
      // Enter in a search box sends no form here: the screen's own. Empty, the sale is rung up: to the cash. Else a
      // scan first, as a scanner ends a code with Enter; and when it was no scan, the keyboard to the first size, never
      // adding it: one stray Enter must not ring up the wrong size, a second does it.
      event.preventDefault();
      if (typed.trim() === "") onEnterEmpty();
      else void scan().then((added) => (added ? undefined : toList()));
    }
  }

  function onListKey(event: KeyboardEvent<HTMLDivElement>) {
    const at = event.target;
    if (!(at instanceof HTMLButtonElement) || !at.matches(PICK)) return;
    const all = picks();
    const here = all.indexOf(at);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      // The last stays the last: ↓ never leaves the list for whatever lies below it.
      (all[here + 1] ?? at).focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      (here > 0 ? all[here - 1] : box.current)?.focus();
    } else if (event.key === "Enter") {
      // The button's own Enter, kept to one press: the browser's click is held back and given here once, so it is the
      // same in every browser, and in the tests' one, which turns no Enter into a click.
      event.preventDefault();
      at.click();
    }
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
          onChange={(event) => retype(event.target.value)}
          onKeyDown={onBoxKey}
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
      {/* A key pressed on a size bubbles up to here, so one listener serves them all. */}
      <div ref={list} data-answers={shown} onKeyDown={onListKey}>
        {answer && answer.asked !== "" && found ? (
          <FoundList
            answer={answer}
            found={found}
            onPick={(item, size) => onPick(item, size, "hand")}
          />
        ) : null}
      </div>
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
  const format = useFormatter();
  const sides = useSides();
  const { product } = item;

  // "mifuko 26 + kilo 35.5": in its vipimo, biggest first, the base unit's words from the books (STK-2).
  const stock = stockText(
    item.stock,
    product,
    item.sizes.map((size) => size.unit),
    words,
  );
  // The sides it is sold on, by name, in the shop's order, joined the reader's language's own way: "Vyakula na
  // Pembejeo", "Vyakula and Pembejeo" (Intl's list, as *Wafanyakazi* joins roles). None known yet while the sides are
  // read.
  const soldOn = format.list(
    (sides ?? [])
      .filter((side) => item.sides.includes(side.id))
      .map((side) => side.name),
    { type: "conjunction" },
  );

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
                  data-pick=""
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
