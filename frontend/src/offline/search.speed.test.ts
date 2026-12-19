// search.speed.test.ts — the counter's search answers 5,000 products in under 50 ms (CAT-7, 03 §14,
// ADR-0026): a search that lags behind typing breaks the counter, and only a test keeps it true as the
// code changes.
//
// The middle time of many searches, never one: a busy CI runner can stall a single search (#409's
// lesson), and one slow answer among forty is the runner's, not the code's. The searches mix short and
// long words, two and three words, and close ones, which take the second pass, the slow one.
// Fake data: 5,000 made-up products, made the same way at every run, so a time compares with the last.
// @vitest-environment node
import { describe, expect, it } from "vitest";

import { onSide, product, tagged } from "@/test/catalog";
import { DAWA, VYAKULA } from "@/test/devices";

import { findProducts, searchIndex, type Catalog } from "./search";

const PRODUCTS = 5000;
const LIMIT_MS = 50;

// Made-up words, the shop's kind: what a product is, for which animal, in what size.
const WHAT = [
  "dawa",
  "chakula",
  "pumba",
  "chumvi",
  "madini",
  "sabuni",
  "chanjo",
  "vitamini",
  "dip",
  "mbegu",
  "mbolea",
  "unga",
  "mashudu",
  "kiuatilifu",
  "lishe",
  "sindano",
];
const FOR = [
  "ng'ombe",
  "kuku",
  "mbuzi",
  "kondoo",
  "nguruwe",
  "mbwa",
  "paka",
  "bata",
  "sungura",
  "punda",
  "samaki",
  "nyuki",
];
const SIZE = [
  "50 ml",
  "100 ml",
  "250 ml",
  "1 L",
  "5 L",
  "1 kg",
  "25 kg",
  "50 kg",
];
const BRANDS = [
  "Shamba",
  "Mkulima",
  "Tegemeo",
  "Faraja",
  "Neema",
  "Baraka",
  "Upendo",
  "Imara",
];
const USES = [
  "kupe",
  "minyoo",
  "viroboto",
  "homa",
  "kuhara",
  "ukuaji",
  "maziwa",
  "mayai",
];

/** A pseudo-random number from a seed, the same at every run (a linear congruential generator). */
function sequence(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1103515245 + 12345) % 2147483648;
    return state / 2147483648;
  };
}

function bigShop(): Catalog {
  const next = sequence(7);
  const pick = <T>(list: readonly T[]): T =>
    list[Math.floor(next() * list.length)] as T;
  const tags = [
    ...BRANDS.map((name, at) => ({
      id: `tag-brand-${String(at)}`,
      group: "brand" as const,
      name,
      synonyms: [],
    })),
    ...USES.map((name, at) => ({
      id: `tag-use-${String(at)}`,
      group: "use" as const,
      name,
      synonyms: [`dawa ya ${name}`, `${name} sana`],
    })),
  ];
  const catalog: Catalog = {
    product: [],
    tag: tags,
    product_tag: [],
    product_side: [],
  };
  for (let n = 0; n < PRODUCTS; n += 1) {
    const name = `${pick(WHAT)} ya ${pick(FOR)} ${pick(BRANDS)} ${pick(SIZE)} ${String(n)}`;
    const item = product(10000 + n, name, {
      id: `product-${String(n)}`,
      other_names: [`${pick(WHAT)} ${pick(FOR)}`],
    });
    catalog.product.push(item);
    catalog.product_tag.push(
      { ...tagged(0, item, pick(tags)), id: `link-a-${String(n)}` },
      { ...tagged(0, item, pick(tags)), id: `link-b-${String(n)}` },
    );
    catalog.product_side.push({
      ...onSide(
        0,
        item,
        n % 3 === 0 ? VYAKULA.id : DAWA.id,
        `${pick(["A", "B", "C", "D"])}${String(n % 40)}`,
      ),
      id: `side-${String(n)}`,
    });
  }
  return catalog;
}

// What sellers type: a word, the start of one, two or three words, a lebo, a shelf, and slips that take
// the close pass.
const TYPED = [
  "kupe",
  "ku",
  "dawa ya",
  "dawa ya kupe",
  "pumba",
  "pumba ya ng'ombe",
  "chakula cha kuku",
  "minyoo",
  "viroboto",
  "sabuni mbwa",
  "shamba",
  "mkulima 50 kg",
  "a12",
  "c3",
  "1 l",
  "pmba",
  "kupi",
  "chumvy",
  "ngombe",
  "vitamni",
  "mbol",
  "sindano ya mbuzi",
  "tegemeo",
  "dip 5 l",
  "lishe kuku",
  "ma",
  "mayai",
  "homa ya kuku",
  "unga ya",
  "faraja 250",
  "kiuatilifu",
  "mashudu ya ng'ombe",
  "nyuki",
  "punda",
  "imara",
  "baraka 1 kg",
  "chanjo",
  "sungura",
  "nguruwe",
  "kondoo",
];

function middle(times: number[]): number {
  const sorted = [...times].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] as number;
}

describe("the counter's search over 5,000 products", () => {
  it(`answers in under ${String(LIMIT_MS)} ms, the middle time of ${String(TYPED.length)} searches`, () => {
    const catalog = bigShop();

    const built = performance.now();
    const dawa = searchIndex(catalog, DAWA.id);
    const buildMs = performance.now() - built;

    // Each search once before timing, as the first call of any function is slower (the engine compiles
    // it): the counter's seller types many searches a day, never only one.
    for (const typed of TYPED) findProducts(dawa, typed);

    const times = TYPED.map((typed) => {
      const start = performance.now();
      findProducts(dawa, typed);
      return performance.now() - start;
    });

    // The times, for the card's Built line, in the failure message too.
    const said = `build ${buildMs.toFixed(0)} ms; search middle ${middle(times).toFixed(1)} ms, slowest ${Math.max(...times).toFixed(1)} ms`;
    expect(middle(times), said).toBeLessThan(LIMIT_MS);
    // Proof the shop is a real one: the searches find something.
    expect(findProducts(dawa, "kupe").products.length, said).toBeGreaterThan(0);
    expect(findProducts(dawa, "pmba").close, said).toBe(true);
  });
});
