// search.rank.test.ts — the order the counter's search gives (CAT-7, 03 §5.14): a word on the name counts
// for more than on another name, which counts for more than on a lebo; this laptop's side first, and what
// this laptop sells often. The tests hold the order, never the weights, so the weights can be tuned.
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
    // No counts yet (no sale is kept on the laptops before SALE-4): the two keep their order.
    const before = ids(findProducts(dawa, "sabuni"));
    expect(before).toEqual([RARELY.id, OFTEN.id]);
    // Twelve sales of one, none of the other: it comes first.
    const often = new Map([[OFTEN.id, 12]]);
    expect(ids(findProducts(dawa, "sabuni", often))).toEqual([
      OFTEN.id,
      RARELY.id,
    ]);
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

  it("lets the side count for more than a few sales", () => {
    // A product of the other side sold a few times here never climbs above this side's own.
    const often = new Map([[ON_VYAKULA.id, 3]]);
    expect(
      ids(findProducts(searchIndex(catalog(), DAWA.id), "mwamba", often)),
    ).toEqual([ON_DAWA.id, ON_VYAKULA.id]);
  });
});
