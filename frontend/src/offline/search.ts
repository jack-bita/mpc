// search.ts — the counter's product search, on the laptop, with no server (CAT-7, 03 §5.14, ADR-0026).
// Owns the search index over the laptop's product list: which words find a product, how a typed text is
// cut into words, the two passes, sure matches first and close ones only when there are none, and the
// order: where the word sits, this laptop's side, and what it sells often; and a barcode's own lookup.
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
import MiniSearch from "minisearch";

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

/** How many times this laptop sold each product lately, by product id: handed in by the screen. No sale
 * is kept on the laptops yet, so nothing fills it before SALE-4; a product it doesn't name sold none. */
export type SoldOften = ReadonlyMap<string, number>;

/** No screen shows more; a longer list only means the seller should type more. */
const MOST = 50;

// Where the word sits. A word on the name is what the product is called; on another name, what some
// customers call it; on a lebo or a shelf, what it is for or where it stands, shared with many others.
// Only the order these give is tested, never the numbers, so they can be tuned with the shop.
const WEIGHTS = { name: 3, otherNames: 2, tagWords: 1, shelf: 1 };
// A product this side sells counts half again: for the same words it comes first, but a far better
// match on another side's product, its name against a lebo, still wins.
const THIS_SIDE = 1.5;
// What this laptop sells often climbs slowly: a tenth of the side's lift per doubling of the sales, so a
// few sales never lift another side's product above this side's own, and a best seller lifts far less
// than a better match. log2(1 + 0) is 0: a product never sold keeps its score.
const PER_DOUBLING = 0.05;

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

  // MiniSearch multiplies each product's score by this, for every word that finds it.
  const lift = (id: string): number =>
    (search.onThisSide.has(id) ? THIS_SIDE : 1) *
    (1 + PER_DOUBLING * Math.log2(1 + (often.get(id) ?? 0)));

  // AND: every typed word must match, so "dawa kupe" narrows what "dawa" found, never widens it.
  const sure = search.index.search(typed, {
    prefix: true,
    combineWith: "AND",
    boost: WEIGHTS,
    boostDocument: lift,
  });
  if (sure.length > 0) return answer(search, sure, false);

  const close = search.index.search(typed, {
    prefix: true,
    fuzzy: closeEnough,
    combineWith: "AND",
    boost: WEIGHTS,
    boostDocument: lift,
  });
  return close.length > 0 ? answer(search, close, true) : NOTHING;
}

/** MiniSearch's results, best first, as product records; ties in name order, then by id, so a list
 * never jumps between two searches. */
function answer(
  search: ProductSearch,
  results: { id: string; score: number }[],
  close: boolean,
): Found {
  const found = results
    .map((result) => ({
      score: result.score,
      item: search.products.get(result.id),
    }))
    .filter(
      (hit): hit is { score: number; item: Schemas["ProductRecord"] } =>
        hit.item !== undefined,
    )
    .sort(
      (a, b) =>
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
