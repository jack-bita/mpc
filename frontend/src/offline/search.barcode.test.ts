// search.barcode.test.ts — a scanned or typed barcode finds its product on the laptop, before any word
// search (CAT-7, CAT-6's note): a product's own barcodes, or a kipimo's, which also names the size.
// Fake data: the made-up shop of src/test/catalog.ts, made-up codes.
import { afterEach, describe, expect, it } from "vitest";

import { product, theLaptopSells, TIKIMALIZA } from "@/test/catalog";
import { DAWA_LAPTOP } from "@/test/devices";
import { PUMBA, PUMBA_KILO } from "@/test/shop-lists";

import { findByBarcode } from "./search";
import { closeShopDatabases, shopDatabase } from "./this-shop";

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

// Tikimaliza's box carries 6001234500017; Pumba's bag of 50 kg, a kipimo, carries 6001234500024. Pumba's
// kilo has no code (""), as most vipimo don't.
const BOX = "6001234500017";
const BAG = "6001234500024";
const PUMBA_BAG = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000390",
  name: "Mfuko 50 kg",
  factor: "50.000",
  is_weighed: false,
  barcode: BAG,
  is_default: false,
};

async function theLaptopHolds(): Promise<void> {
  await theLaptopSells(db());
  await db().product.put({ ...TIKIMALIZA, barcodes: [BOX] });
  await db().selling_unit.bulkPut([PUMBA_KILO, PUMBA_BAG]);
}

afterEach(async () => {
  await db().delete();
  closeShopDatabases();
});

describe("a barcode", () => {
  it("on a product finds that product, with no size", async () => {
    await theLaptopHolds();
    const hits = await findByBarcode(db(), BOX);
    expect(hits).toEqual([
      { product: { ...TIKIMALIZA, barcodes: [BOX] }, sellingUnit: null },
    ]);
  });

  it("on a kipimo finds its product and that kipimo", async () => {
    await theLaptopHolds();
    expect(await findByBarcode(db(), BAG)).toEqual([
      { product: PUMBA, sellingUnit: PUMBA_BAG },
    ]);
  });

  it("as a scanner sends it, with the Enter and spaces around it", async () => {
    await theLaptopHolds();
    expect(await findByBarcode(db(), ` ${BAG}\n`)).toHaveLength(1);
  });

  it("left empty finds nothing, though most vipimo have no code", async () => {
    // Pumba's kilo keeps "" as its barcode: an empty scan must never bring every such kipimo.
    await theLaptopHolds();
    for (const typed of ["", "  ", "\n"])
      expect(await findByBarcode(db(), typed)).toEqual([]);
  });

  it("no product holds finds nothing", async () => {
    await theLaptopHolds();
    expect(await findByBarcode(db(), "6009999999999")).toEqual([]);
  });

  it("of an archived product finds nothing, though its kipimo is still on the laptop", async () => {
    // Pumba archived: its row leaves the product drawer, its vipimo stay (CAT-6 keeps each list's rows).
    await theLaptopHolds();
    await db().product.delete(PUMBA.id);
    expect(await findByBarcode(db(), BAG)).toEqual([]);
  });

  it("a product and its own kipimo share finds the product once, with that kipimo", async () => {
    // Pumba's own code is printed on its bag too: one product, so one hit, the bag's, which names the size.
    await theLaptopHolds();
    await db().product.put({ ...PUMBA, barcodes: [BAG] });
    expect(await findByBarcode(db(), BAG)).toEqual([
      { product: { ...PUMBA, barcodes: [BAG] }, sellingUnit: PUMBA_BAG },
    ]);
  });

  it("two products share finds both, so the seller picks", async () => {
    // Nothing on the server stops two products from sharing a code (CAT-1): both come, in name order.
    await theLaptopHolds();
    const twin = product(391, "Dipshamba 500 ml", { barcodes: [BOX] });
    await db().product.put(twin);
    const hits = await findByBarcode(db(), BOX);
    expect(hits.map((hit) => hit.product.name)).toEqual([
      twin.name,
      TIKIMALIZA.name,
    ]);
  });
});
