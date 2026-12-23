// search.ts — the counter's product search, on the laptop, with no server (CAT-7, 03 §5.14, ADR-0026).
// Owns the search index over the laptop's product list: which words find a product, how a typed text is
// cut into words, the two passes, sure matches first and close ones only when there are none, and the
// order: where the word sits, then this laptop's side, then what it sells most; and a barcode's own lookup.
//
// Why on the laptop: search is the sale screen's strongest part (spec principle 4), and the counter
// works with the internet down (ADR-0019). The office's Bidhaa searches on the server instead (CAT-3).
// The two share only how a word is folded (src/lib/fold.ts, shared/test-vectors/fold.json), so "KUPE"
// and "kupé" mean "kupe" on both. They match differently, each to its screen: Bidhaa finds the typed text
// anywhere inside a word ("maliza" finds Tikimaliza), and close words by their likeness (trigrams); the
// counter needs each typed word to start a word, every word to match, apostrophes dropped ("ngombe"
// finds "ng'ombe", "dawa kupe" finds a tick medicine), and allows a letter or two off. So a text can find
// a product in one and not the other.
//
// The index is MiniSearch's: each word points to the products that hold it, so a search reads a few
// short lists, never every product. It lives in memory only and is built again from the drawers when
// they change (use-product-search.ts): building it is quick, and a saved copy would be one more thing to
// keep true.
import MiniSearch, { type SearchResult } from "minisearch";

import type { components } from "@/api/schema";
import { fold } from "@/lib/fold";

import type { ShopDatabase } from "./db";

type Schemas = components["schemas"];

/** The four drawers the search reads, as a sync leaves them (CAT-6). */
export interface Catalog {
  product: Schemas["ProductRecord"][];
  tag: Schemas["TagRecord"][];
  product_tag: Schemas["ProductTagRecord"][];
  product_side: Schemas["ProductSideRecord"][];
}

/** What a search found: the products, best first, and whether they only come close to what was typed. */
export interface Found {
  products: Schemas["ProductRecord"][];
  /** Nothing held the typed words, and these are a letter or two off: the screen says so, as Bidhaa
   * does ("Zinazokaribia 'pmba'"), so a seller never takes Pamba for the Pumba they asked for. */
  close: boolean;
}

/** One product's words, as the index holds them: one entry per product. */
interface Entry {
  id: string;
  name: string;
  otherNames: string;
  /** Every lebo on the product, each with its other words: "Kupe dawa ya kupe tick ticks". A brand is a
   * lebo of the brand group, so it is here too. */
  tagWords: string;
  /** The shelf label of this laptop's side only: B7 means the Dawa shelf on Dawa's laptop, and nothing
   * on Vyakula's, whose shelves have labels of their own. */
  shelf: string;
}

/** The index, with the product records it answers with. */
export interface ProductSearch {
  index: MiniSearch<Entry>;
  products: Map<string, Schemas["ProductRecord"]>;
  /** The products sold on this laptop's side, which come first for the same words. */
  onThisSide: Set<string>;
}

/** How many of this laptop's sales each product was in lately, by product id: handed in by the screen, which
 * counts them live (useSoldOften, often.ts, SALE-16). A product it doesn't name was in none. */
export type SoldOften = ReadonlyMap<string, number>;

/** No screen shows more; a longer list only means the seller should type more. */
const MOST = 50;

// Where a word sits, best first. A word on the name is what the product is called; on another name, what some
// customers call it; on a lebo or a shelf, what it is for or where it stands, shared with many others.
const PLACES: Record<string, number> = {
  name: 0,
  otherNames: 1,
  tagWords: 2,
  shelf: 2,
};
const LAST_PLACE = 2;

const NOTHING: Found = { products: [], close: false };

// Where words end: spaces, punctuation and signs; "Ultra-kill" is "ultra" and "kill", and so is
// "Ultra+Kill". \p{Z} is any space, \p{P} any punctuation, \p{S} any sign (+, =, °, $), which
// MiniSearch's own splitter leaves inside a word, so "kill" would never find "Ultra+Kill".
const BETWEEN_WORDS = /[\n\r\p{Z}\p{P}\p{S}]+/u;
// An apostrophe inside a word is taken out first, so "ng'ombe" is one word, "ngombe", and meets the
// "ngombe" a seller types without it; the curly ones too, as a phone types them, and the two accent
// signs a keyboard gives when the apostrophe key is missed (´ and `), which are signs, not apostrophes,
// and would cut "ng´ombe" in two. This is the splitter's rule, not fold's: fold keeps the apostrophe,
// as the server's core_fold does (fold.json).
const APOSTROPHES = /['’‘´`]/g;
// A size is a number and its unit, written together or apart: "25kg" and "25 kg", "1L" and "1 L".
// Where a number is followed by a letter, the two are cut apart, so both ways give "25" and "kg" and
// meet. Only a number then a letter: a shelf label is a letter then a number ("B7", "A12"), and cut, its
// "b" and "7" would find every word that starts with either, "Bata 750 ml" with them.
const NUMBER_THEN_LETTER = /(\p{N})(?=\p{L})/gu;

/** A text cut into words, for the index and for what is typed alike. */
function words(text: string): string[] {
  return text
    .replace(APOSTROPHES, "")
    .replace(NUMBER_THEN_LETTER, "$1 ")
    .split(BETWEEN_WORDS);
}

/** One word in its plain form, or null for an empty one, which MiniSearch then leaves out. */
function plainWord(word: string): string | null {
  const folded = fold(word);
  return folded === "" ? null : folded;
}

/** How far a word may be off in the close pass: about a letter in five, and none below four letters.
 * MiniSearch reads a fraction as a share of the word's length, rounded: 4 to 7 letters, one letter off;
 * 8 to 12, two. Without the guard, a three-letter word would round up to one letter off too, and a slip
 * that short matches too much: "dap" would bring "Dip 1 L". Two letters round down to none by
 * themselves. */
function closeEnough(word: string): number | false {
  return word.length >= 4 ? 0.2 : false;
}

/** Reads the laptop's product list from its drawers. Only active products are in `product` (CAT-6); the
 * other three keep rows of archived ones, which searchIndex leaves out. */
export async function readCatalog(db: ShopDatabase): Promise<Catalog> {
  const [product, tag, product_tag, product_side] = await Promise.all([
    db.product.toArray(),
    db.tag.toArray(),
    db.product_tag.toArray(),
    db.product_side.toArray(),
  ]);
  return { product, tag, product_tag, product_side };
}

/** Builds the index over a product list, for a laptop on `side`. */
export function searchIndex(catalog: Catalog, side: string): ProductSearch {
  const products = new Map(catalog.product.map((item) => [item.id, item]));
  const tags = new Map(catalog.tag.map((tag) => [tag.id, tag]));

  // Each product's lebo words, gathered by product. An archived product's links are still on the
  // laptop (CAT-6 keeps each list's rows by their own state), and are gathered too, but never read: an
  // entry is made only for a product in the product drawer, which holds active ones alone.
  const tagWords = new Map<string, string[]>();
  for (const link of catalog.product_tag) {
    const tag = tags.get(link.tag);
    // A lebo the laptop doesn't hold yet, mid-sync, adds no words rather than stopping the search.
    if (tag === undefined) continue;
    const gathered = tagWords.get(link.product) ?? [];
    gathered.push(tag.name, ...tag.synonyms);
    tagWords.set(link.product, gathered);
  }

  const shelves = new Map<string, string>();
  const onThisSide = new Set<string>();
  for (const row of catalog.product_side)
    if (row.side === side) {
      shelves.set(row.product, row.shelf_label);
      onThisSide.add(row.product);
    }

  const index = new MiniSearch<Entry>({
    fields: ["name", "otherNames", "tagWords", "shelf"],
    tokenize: words,
    processTerm: plainWord,
  });
  index.addAll(
    catalog.product.map((item) => ({
      id: item.id,
      name: item.name,
      otherNames: item.other_names.join(" "),
      tagWords: (tagWords.get(item.id) ?? []).join(" "),
      shelf: shelves.get(item.id) ?? "",
    })),
  );
  return { index, products, onThisSide };
}

/** The products a typed text finds, in two passes, as the server's search (CAT-3): every typed word as
 * the start of a word the product holds; only when that finds nothing, a word a letter or two off too,
 * marked close. One pass with both would bring Pamba (cotton wool) beside the Pumba asked for, as the
 * two are a letter apart. */
export function findProducts(
  search: ProductSearch,
  typed: string,
  often: SoldOften = new Map(),
): Found {
  // Nothing worth searching for (spaces, a dash): no product, rather than MiniSearch's empty answer to
  // an empty query read as "nothing found".
  if (words(typed).every((word) => plainWord(word) === null)) return NOTHING;

  // AND: every typed word must match, so "dawa kupe" narrows what "dawa" found, never widens it.
  const sure = search.index.search(typed, {
    prefix: true,
    combineWith: "AND",
  });
  if (sure.length > 0) return answer(search, typed, often, sure, false);

  const close = search.index.search(typed, {
    prefix: true,
    fuzzy: closeEnough,
    combineWith: "AND",
  });
  return close.length > 0 ? answer(search, typed, often, close, true) : NOTHING;
}

/** How well a product holds what was typed, 0 the best: by the weakest typed word, each at the best place it is found.
 * "lambo madini" on a product named Madini with a lebo Lambo is a lebo's match: only half of what was asked for is its
 * name. `match` is MiniSearch's: each of the product's own words that matched, with the parts of its entry it is in. */
function placeOf(match: Record<string, string[]>, asked: string[]): number {
  const found = Object.entries(match);
  return Math.max(
    ...asked.map((word) => {
      // The product's words this typed word starts. In the close pass a letter off starts none: then all that matched.
      const starts = found.filter(([held]) => held.startsWith(word));
      const places = (starts.length > 0 ? starts : found).flatMap(
        ([, fields]) => fields.map((field) => PLACES[field] ?? LAST_PLACE),
      );
      return Math.min(LAST_PLACE, ...places);
    }),
  );
}

/**
 * MiniSearch's results as product records, in the counter's order (Jack, SALE-16's review):
 *   1. where the typed words sit: on the name, then another name, then a lebo or a shelf;
 *   2. this side's products, which this counter can sell;
 *   3. what this laptop sells most;
 *   4. how well the words fit, MiniSearch's own score;
 *   5. by name, then by id, so a list never jumps between two searches.
 *
 * One after the other, never mixed into one number, as they were at first: the score also favours a word few products
 * hold and a short name, so Punje, in 2 sales, stood above Pumba, in 40, for "pu".
 */
function answer(
  search: ProductSearch,
  typed: string,
  often: SoldOften,
  results: SearchResult[],
  close: boolean,
): Found {
  const asked = words(typed)
    .map(plainWord)
    .filter((word) => word !== null);
  const found = results
    .map((result) => {
      const id = result.id as string;
      return {
        item: search.products.get(id),
        place: placeOf(result.match, asked),
        side: search.onThisSide.has(id) ? 0 : 1,
        sales: often.get(id) ?? 0,
        score: result.score,
      };
    })
    .filter(
      (hit): hit is typeof hit & { item: Schemas["ProductRecord"] } =>
        hit.item !== undefined,
    )
    .sort(
      (a, b) =>
        a.place - b.place ||
        a.side - b.side ||
        b.sales - a.sales ||
        b.score - a.score ||
        a.item.name.localeCompare(b.item.name) ||
        a.item.id.localeCompare(b.item.id),
    )
    .slice(0, MOST)
    .map((hit) => hit.item);
  return { products: found, close };
}

/** A product a barcode found, and the kipimo it names, if the code was a kipimo's. */
export interface BarcodeHit {
  product: Schemas["ProductRecord"];
  /** The size the code is printed on (the bag of 50 kg), or null for a product's own code. */
  sellingUnit: Schemas["SellingUnitRecord"] | null;
}

/** The products a scanned or typed code finds: a product whose barcodes hold it, and a kipimo's product,
 * with that kipimo. Read through the drawers' own indexes (CAT-6: `*barcodes` on products, `barcode` on
 * vipimo), so a scan never waits on the word index. Usually one; every one when two share a code, as
 * nothing on the server stops it (CAT-1), so the seller picks rather than the laptop guessing. */
export async function findByBarcode(
  db: ShopDatabase,
  typed: string,
): Promise<BarcodeHit[]> {
  // A scanner types the code and an Enter; a person may leave spaces. Nothing else is changed: a code is
  // read as printed, never folded.
  const code = typed.trim();
  // Most vipimo keep "" as their barcode: an empty code would bring every one of them.
  if (code === "") return [];

  const [owners, units] = await Promise.all([
    db.product.where("barcodes").equals(code).toArray(),
    db.selling_unit.where("barcode").equals(code).toArray(),
  ]);
  // Each kipimo's product, read in one go. An archived product's vipimo stay on the laptop (CAT-6); its
  // product row doesn't, so it is left out here as the word search leaves it out.
  const parents = await db.product.bulkGet(units.map((unit) => unit.product));
  const bySize: BarcodeHit[] = [];
  units.forEach((unit, at) => {
    const item = parents[at];
    if (item !== undefined) bySize.push({ product: item, sellingUnit: unit });
  });
  // A product whose own code is also one of its vipimo's (the box and its only size printed alike) is
  // one product, not two: the kipimo's hit says more, the size, so it stays and the product's own goes.
  // Otherwise the screen would ask the seller to pick between a product and itself.
  const sized = new Set(bySize.map((hit) => hit.product.id));
  const hits: BarcodeHit[] = [
    ...bySize,
    ...owners
      .filter((item) => !sized.has(item.id))
      .map((item) => ({ product: item, sellingUnit: null })),
  ];
  return hits.sort(
    (a, b) =>
      a.product.name.localeCompare(b.product.name) ||
      a.product.id.localeCompare(b.product.id),
  );
}
