// search.rank.test.ts — the order the counter's search gives (CAT-7, 03 §5.14): a word on the name counts
// for more than on another name, which counts for more than on a lebo; then this laptop's side first; then what this
// laptop sells most (SALE-16); and only then how well the words fit.
// Fake data: made-up products, as src/test/catalog.ts makes them.
import { describe, expect, it } from "vitest";

import { onSide, product, tagged } from "@/test/catalog";
import { DAWA, VYAKULA } from "@/test/devices";

import { findProducts, searchIndex, type Catalog } from "./search";

const LICK = {
  id: "019a5e00-0000-7000-8000-000000000350",
  group: "use" as const,
  name: "Lambo",
  synonyms: ["jiwe la kulamba"],
};

// Three products the word "lambo" finds: by name, by another name, by a lebo. As in a real shop, every
// product has a long name and a few other names, and the name holding "lambo" is the longest: a search
// favours a word in a short field, so without the weights the other name and the lebo would come first.
const BY_NAME = product(351, "Lambo ya ng'ombe wa maziwa kilo tano", {
  other_names: ["jiwe la chumvi", "madini"],
});
const BY_OTHER_NAME = product(352, "Chumvi ya mifugo", {
  other_names: ["lambo", "chumvi ya mawe"],
});
const BY_TAG = product(353, "Madini ya mifugo", {
  other_names: ["madini ya ng'ombe", "chumvi"],
});

// Two products alike in every word, one sold on Dawa, the other on Vyakula.
const ON_DAWA = product(354, "Chumvi ya mwamba");
const ON_VYAKULA = product(355, "Chumvi ya mwamba");

// Two more alike in every word, both on Dawa.
const RARELY = product(356, "Sabuni ya mbwa");
const OFTEN = product(357, "Sabuni ya mbwa");

function catalog(): Catalog {
  const items = [
    BY_NAME,
    BY_OTHER_NAME,
    BY_TAG,
    ON_DAWA,
    ON_VYAKULA,
    RARELY,
    OFTEN,
  ];
  return {
    product: items,
    tag: [LICK],
    product_tag: [tagged(360, BY_TAG, LICK)],
    product_side: [
      ...[BY_NAME, BY_OTHER_NAME, BY_TAG, ON_DAWA, RARELY, OFTEN].map(
        (item, at) => onSide(370 + at, item, DAWA.id, ""),
      ),
      onSide(380, ON_VYAKULA, VYAKULA.id, ""),
    ],
  };
}

/** The Dawa laptop's search over `items`, all sold on Dawa, among a hundred others, as in a real shop: how rare a word
 * is counts for nothing in a shop of two products. */
function onDawa(items: Catalog["product"]) {
  const others = Array.from({ length: 100 }, (_, at) =>
    product(500 + at, `Dawa aina ${String(at)}`),
  );
  const all = [...items, ...others];
  return searchIndex(
    {
      product: all,
      tag: [],
      product_tag: [],
      product_side: all.map((item, at) => onSide(700 + at, item, DAWA.id, "")),
    },
    DAWA.id,
  );
}

function ids(found: { products: { id: string }[] }): string[] {
  return found.products.map((item) => item.id);
}

describe("the counter's search order", () => {
  it("puts a word on the name before one on another name, and that before one on a lebo", () => {
    expect(ids(findProducts(searchIndex(catalog(), DAWA.id), "lambo"))).toEqual(
      [BY_NAME.id, BY_OTHER_NAME.id, BY_TAG.id],
    );
  });

  it("puts this laptop's side first, for the same words", () => {
    // The Dawa laptop and the Vyakula laptop read the same words, each its own side's product first.
    expect(
      ids(findProducts(searchIndex(catalog(), DAWA.id), "mwamba")),
    ).toEqual([ON_DAWA.id, ON_VYAKULA.id]);
    expect(
      ids(findProducts(searchIndex(catalog(), VYAKULA.id), "mwamba")),
    ).toEqual([ON_VYAKULA.id, ON_DAWA.id]);
  });

  it("still finds another side's product, first when it is alone", () => {
    // A customer at the Dawa counter asks for what only Vyakula sells: it is found, and nothing is
    // above it.
    const only = { ...catalog(), product: [ON_VYAKULA] };
    expect(ids(findProducts(searchIndex(only, DAWA.id), "mwamba"))).toEqual([
      ON_VYAKULA.id,
    ]);
  });

  it("puts what this laptop sells often first, for the same words", () => {
    const dawa = searchIndex(catalog(), DAWA.id);
    // With no sale of either counted, the two keep their order.
    const before = ids(findProducts(dawa, "sabuni"));
    expect(before).toEqual([RARELY.id, OFTEN.id]);
    // Twelve sales of one, none of the other: it comes first.
    const often = new Map([[OFTEN.id, 12]]);
    expect(ids(findProducts(dawa, "sabuni", often))).toEqual([
      OFTEN.id,
      RARELY.id,
    ]);
  });

  it("puts the best seller first though the other's word is rarer in the shop", () => {
    // Typed "pu": three products are a pumba and one a punje, so a search alone favours the rare word. Forty sales
    // against two say what the customer most likely wants (Jack, SALE-16's review).
    const pumba = product(390, "Pumba ya mahindi");
    const punje = product(391, "Punje za mahindi");
    const shop = onDawa([
      pumba,
      punje,
      product(392, "Pumba ya ngano"),
      product(393, "Pumba ya mchele"),
    ]);
    const often = new Map([
      [pumba.id, 40],
      [punje.id, 2],
    ]);
    expect(ids(findProducts(shop, "pu", often)).slice(0, 2)).toEqual([
      pumba.id,
      punje.id,
    ]);
  });

  it("puts the best seller first though the other's name is shorter", () => {
    // "Pumba" is all of one name and a third of the other's, which a search alone favours.
    const short = product(394, "Pumba");
    const long = product(395, "Pumba ya mahindi");
    const often = new Map([
      [short.id, 2],
      [long.id, 40],
    ]);
    expect(ids(findProducts(onDawa([short, long]), "pumba", often))).toEqual([
      long.id,
      short.id,
    ]);
  });

  it("puts the best seller first among close answers too", () => {
    const short = product(394, "Pumba");
    const long = product(395, "Pumba ya mahindi");
    const found = findProducts(
      onDawa([short, long]),
      "pmba",
      new Map([[long.id, 40]]),
    );
    expect(found.close).toBe(true);
    expect(ids(found)).toEqual([long.id, short.id]);
  });

  it("keeps a word on the name before a best seller's lebo", () => {
    // Forty sales say nothing of what was typed: "lambo" is the name of one, and only a lebo of the other.
    const often = new Map([[BY_TAG.id, 40]]);
    expect(
      ids(findProducts(searchIndex(catalog(), DAWA.id), "lambo", often)),
    ).toEqual([BY_NAME.id, BY_OTHER_NAME.id, BY_TAG.id]);
  });

  it("goes by the weakest of two typed words", () => {
    // "lambo madini": both on one's names; the other has "madini" on its name, and "lambo" on its lebo alone.
    const often = new Map([[BY_TAG.id, 40]]);
    expect(
      ids(findProducts(searchIndex(catalog(), DAWA.id), "lambo madini", often)),
    ).toEqual([BY_NAME.id, BY_TAG.id]);
  });

  it("lets a far better match on another side's product beat this side's lebo match", () => {
    // On the Dawa laptop, "lambo" is the name of a Vyakula product, and only a lebo of a Dawa one: the
    // name is what the seller asked for, so it comes first, side or not.
    const named = product(358, "Lambo ya ng'ombe wa maziwa kilo tano", {
      other_names: ["jiwe la chumvi", "madini"],
    });
    const mixed: Catalog = {
      product: [named, BY_TAG],
      tag: [LICK],
      product_tag: [tagged(361, BY_TAG, LICK)],
      product_side: [
        onSide(381, named, VYAKULA.id, ""),
        onSide(382, BY_TAG, DAWA.id, ""),
      ],
    };
    expect(ids(findProducts(searchIndex(mixed, DAWA.id), "lambo"))).toEqual([
      named.id,
      BY_TAG.id,
    ]);
  });

  it("lets the side count for more than any sales", () => {
    // A product of the other side never climbs above this side's own, however often it was sold here: the laptop was
    // the other side's once, and this counter can't sell it now.
    const often = new Map([[ON_VYAKULA.id, 40]]);
    expect(
      ids(findProducts(searchIndex(catalog(), DAWA.id), "mwamba", often)),
    ).toEqual([ON_DAWA.id, ON_VYAKULA.id]);
  });
});
