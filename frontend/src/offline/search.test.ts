// search.test.ts — the counter finds products by their words, offline (CAT-7, 03 §5.14, ADR-0026): a
// product's name, its other names, its lebo and their other words, and this side's shelf label; sure
// matches first, close ones only when there are none; an archived product never.
// Fake data: the made-up shop of src/test/catalog.ts.
import { afterEach, describe, expect, it } from "vitest";

import {
  ARCHIVED,
  DIPSHAMBA,
  MINYOO,
  PAMBA,
  product,
  PUMBA_ON_VYAKULA,
  shopCatalog,
  theLaptopSells,
  TIKIMALIZA,
} from "@/test/catalog";
import { DAWA, DAWA_LAPTOP, VYAKULA } from "@/test/devices";
import { PUMBA } from "@/test/shop-lists";

import { closeShopDatabases, shopDatabase } from "./this-shop";
import { findProducts, readCatalog, searchIndex, type Found } from "./search";

/** The search on the Dawa laptop, over the made-up shop. */
const dawa = searchIndex(shopCatalog(), DAWA.id);

/** The names found, in their order: easier to read in a failure than whole records. */
function names(found: Found): string[] {
  return found.products.map((item) => item.name);
}

describe("the counter's search finds a product", () => {
  it("by a lebo: 'kupe' brings every tick medicine", () => {
    // No product is called "kupe": both carry the lebo Kupe (CAT-10's "dawa ya kupe").
    expect(names(findProducts(dawa, "kupe")).sort()).toEqual(
      [DIPSHAMBA.name, TIKIMALIZA.name].sort(),
    );
  });

  it("by a lebo's other words", () => {
    expect(names(findProducts(dawa, "tick")).sort()).toEqual(
      [DIPSHAMBA.name, TIKIMALIZA.name].sort(),
    );
  });

  it("by its name, its other names, its brand and this side's shelf label", () => {
    expect(names(findProducts(dawa, "tikimaliza"))).toEqual([TIKIMALIZA.name]);
    expect(names(findProducts(dawa, "kuogesha"))).toEqual([TIKIMALIZA.name]);
    // A brand is a lebo of the brand group, so it is found as any lebo is.
    expect(names(findProducts(dawa, "shamba pharma"))).toEqual([
      TIKIMALIZA.name,
    ]);
    expect(names(findProducts(dawa, "b7"))).toEqual([TIKIMALIZA.name]);
  });

  it("by the start of a word, as the seller types", () => {
    expect(names(findProducts(dawa, "tikim"))).toEqual([TIKIMALIZA.name]);
    expect(names(findProducts(dawa, "kup")).sort()).toEqual(
      [DIPSHAMBA.name, TIKIMALIZA.name].sort(),
    );
  });

  it("whatever the capitals and accents typed", () => {
    expect(names(findProducts(dawa, "KUPÉ")).sort()).toEqual(
      [DIPSHAMBA.name, TIKIMALIZA.name].sort(),
    );
  });

  it("by a size written together or apart: '25kg' and '25 kg' meet", () => {
    // Sellers and Meneja write sizes both ways all day: each way must find the other.
    const apart = product(398, "Pumba 25 kg");
    const together = product(399, "Mahindi 25KG");
    const sizes = searchIndex(
      {
        ...shopCatalog(),
        product: [...shopCatalog().product, apart, together],
      },
      DAWA.id,
    );
    expect(names(findProducts(sizes, "pumba 25kg"))).toEqual([apart.name]);
    expect(names(findProducts(sizes, "mahindi 25 kg"))).toEqual([
      together.name,
    ]);
    expect(names(findProducts(sizes, "25kg")).sort()).toEqual(
      [together.name, apart.name].sort(),
    );
  });

  it("by a shelf label, kept whole: 'b7' is that shelf, not every 'b' and '7'", () => {
    // A letter then a number is never cut, so "b7" doesn't also bring a "Bata 750 ml".
    const bata = product(400, "Chakula cha bata 750 g");
    const withBata = {
      ...shopCatalog(),
      product: [...shopCatalog().product, bata],
    };
    expect(names(findProducts(searchIndex(withBata, DAWA.id), "b7"))).toEqual([
      TIKIMALIZA.name,
    ]);
  });

  it("with or without the apostrophe of ng'ombe, curly, plain or an accent sign", () => {
    // Pumba's lebo is "Chakula cha ng'ombe": a seller types ngombe, ng'ombe, ng’ombe on a phone, or
    // ng´ombe and ng`ombe when the apostrophe key is missed. Each a sure match, never a close one.
    for (const typed of ["ngombe", "ng'ombe", "ng’ombe", "ng´ombe", "ng`ombe"])
      expect(findProducts(dawa, typed)).toEqual({
        products: [PUMBA],
        close: false,
      });
  });

  it("by a word a sign joins to another: 'kill' finds 'Ultra+Kill'", () => {
    const ultra = product(401, "Ultra+Kill 1 L");
    const joined = searchIndex(
      { ...shopCatalog(), product: [...shopCatalog().product, ultra] },
      DAWA.id,
    );
    expect(findProducts(joined, "kill")).toEqual({
      products: [ultra],
      close: false,
    });
    expect(findProducts(joined, "ultra kill")).toEqual({
      products: [ultra],
      close: false,
    });
  });
});

describe("the counter's search narrows", () => {
  it("as more words are typed: every word must match", () => {
    // "dawa" alone brings the worm medicine too; "dawa kupe" only what holds both.
    expect(names(findProducts(dawa, "dawa"))).toContain(MINYOO.name);
    expect(names(findProducts(dawa, "dawa kupe")).sort()).toEqual(
      [DIPSHAMBA.name, TIKIMALIZA.name].sort(),
    );
  });

  it("to nothing when nothing is typed", () => {
    for (const typed of ["", "   ", "-"])
      expect(findProducts(dawa, typed)).toEqual({ products: [], close: false });
  });

  it("never to an archived product, though its lebo and side are still on the laptop", () => {
    // Kupekwisha's lebo link to Kupe and its shelf B9 stayed behind when it was archived (CAT-6).
    expect(names(findProducts(dawa, "kupekwisha"))).toEqual([]);
    expect(names(findProducts(dawa, "b9"))).toEqual([]);
    expect(names(findProducts(dawa, "kupe"))).not.toContain(ARCHIVED.name);
  });

  it("to this side's shelf label, never another side's", () => {
    // F9 is Pumba's shelf on Vyakula: on the Dawa laptop it means nothing; on Vyakula's, Pumba.
    expect(PUMBA_ON_VYAKULA.shelf_label).toBe("F9");
    expect(names(findProducts(dawa, "f9"))).toEqual([]);
    const vyakula = searchIndex(shopCatalog(), VYAKULA.id);
    expect(names(findProducts(vyakula, "f9"))).toEqual([PUMBA.name]);
  });

  it("to 50 products at most", () => {
    const many = shopCatalog();
    for (let n = 0; n < 60; n += 1)
      many.product.push({ ...MINYOO, id: `minyoo-${String(n)}` });
    expect(
      findProducts(searchIndex(many, DAWA.id), "minyoo").products,
    ).toHaveLength(50);
  });
});

describe("a close match", () => {
  it("comes only when nothing is a sure one, and says so", () => {
    // "pmba": a letter missing from "pumba", and "pamba" a letter off too.
    const found = findProducts(dawa, "pmba");
    expect(found.close).toBe(true);
    expect(names(found).sort()).toEqual([PAMBA.name, PUMBA.name].sort());
  });

  it("never comes beside a sure one", () => {
    // "pumba" finds Pumba for sure, so Pamba, a letter off, stays out.
    expect(findProducts(dawa, "pumba")).toEqual({
      products: [PUMBA],
      close: false,
    });
  });

  it("needs four letters typed: 'dap' brings nothing, though 'dip' is a letter off", () => {
    // Three letters are the edge: MiniSearch would allow them one letter off (0.6 rounds to 1), and a slip
    // that short matches too much. Two letters round to none by themselves.
    const dip = product(397, "Dip 1 L");
    const withDip = {
      ...shopCatalog(),
      product: [...shopCatalog().product, dip],
    };
    const search = searchIndex(withDip, DAWA.id);
    // "dip" finds it, Dipshamba beside it by the start of its word.
    expect(names(findProducts(search, "dip"))).toContain(dip.name);
    expect(findProducts(search, "dap")).toEqual({ products: [], close: false });
  });

  it("is tried on every word, and each must still match", () => {
    // "pmba mahindi": the first word close, the second sure: still Pumba, marked close.
    expect(findProducts(dawa, "pmba mahindi")).toEqual({
      products: [PUMBA],
      close: true,
    });
  });
});

describe("the laptop's product list", () => {
  afterEach(async () => {
    const db = shopDatabase(DAWA_LAPTOP.shop.id);
    await db.delete();
    closeShopDatabases();
  });

  it("is read from its four drawers, as a sync left them", async () => {
    const db = shopDatabase(DAWA_LAPTOP.shop.id);
    await theLaptopSells(db);
    const read = await readCatalog(db);
    const catalog = shopCatalog();
    // Order aside: the drawers give rows by id.
    expect(read.product).toHaveLength(catalog.product.length);
    expect(read.tag).toHaveLength(catalog.tag.length);
    expect(read.product_tag).toHaveLength(catalog.product_tag.length);
    expect(read.product_side).toHaveLength(catalog.product_side.length);
    expect(
      names(findProducts(searchIndex(read, DAWA.id), "kupe")).sort(),
    ).toEqual([DIPSHAMBA.name, TIKIMALIZA.name].sort());
  });
});
