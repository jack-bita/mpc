// search.ts — the counter's product search, on the laptop, with no server (CAT-7, 03 §5.14, ADR-0026).
// Owns the search index over the laptop's product list: which words find a product, how a typed text is
// cut into words, and the two passes, sure matches first and close ones only when there are none.
//
// Why on the laptop: search is the sale screen's strongest part (spec principle 4), and the counter
// works with the internet down (ADR-0019). The office's Bidhaa searches on the server instead (CAT-3);
// both fold words with the same rule (src/lib/fold.ts, shared/test-vectors/fold.json), so a word that
// finds a product in the office finds it at the counter.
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
}

/** No screen shows more; a longer list only means the seller should type more. */
const MOST = 50;

const NOTHING: Found = { products: [], close: false };

// Where words end: spaces and punctuation, as MiniSearch's own splitter; "Ultra-kill" is "ultra" and
// "kill". \p{Z} is any space, \p{P} any punctuation.
const BETWEEN_WORDS = /[\n\r\p{Z}\p{P}]+/u;
// An apostrophe inside a word is taken out first, so "ng'ombe" is one word, "ngombe", and meets the
// "ngombe" a seller types without it; the curly ones too, as a phone types them. This is the splitter's
// rule, not fold's: fold keeps the apostrophe, as the server's core_fold does (fold.json).
const APOSTROPHES = /['’‘]/g;

/** A text cut into words, for the index and for what is typed alike. */
function words(text: string): string[] {
  return text.replace(APOSTROPHES, "").split(BETWEEN_WORDS);
}

/** One word in its plain form, or null for an empty one, which MiniSearch then leaves out. */
function plainWord(word: string): string | null {
  const folded = fold(word);
  return folded === "" ? null : folded;
}

/** How far a word may be off in the close pass: about a letter in five, and none below four letters,
 * as a short word one letter off matches nearly anything ("ya", "yai"). MiniSearch reads a fraction as a
 * share of the word's length, rounded: 4 to 7 letters, one letter off; 8 to 12, two. */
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
  for (const row of catalog.product_side)
    if (row.side === side) shelves.set(row.product, row.shelf_label);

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
  return { index, products };
}

/** The products a typed text finds, in two passes, as the server's search (CAT-3): every typed word as
 * the start of a word the product holds; only when that finds nothing, a word a letter or two off too,
 * marked close. One pass with both would bring "kuku" feed among the "kupe" medicines. */
export function findProducts(search: ProductSearch, typed: string): Found {
  // Nothing worth searching for (spaces, a dash): no product, rather than MiniSearch's empty answer to
  // an empty query read as "nothing found".
  if (words(typed).every((word) => plainWord(word) === null)) return NOTHING;

  // AND: every typed word must match, so "dawa kupe" narrows what "dawa" found, never widens it.
  const sure = search.index.search(typed, {
    prefix: true,
    combineWith: "AND",
  });
  if (sure.length > 0) return answer(search, sure, false);

  const close = search.index.search(typed, {
    prefix: true,
    fuzzy: closeEnough,
    combineWith: "AND",
  });
  return close.length > 0 ? answer(search, close, true) : NOTHING;
}

/** MiniSearch's results, best first, as product records; ties in name order, so a list never jumps. */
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
    .sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name))
    .slice(0, MOST)
    .map((hit) => hit.item);
  return { products: found, close };
}
