// stock.test.ts — a product's stock on one side, read on the laptop from the totals it pulled (STK-2),
// and the words it is written in (formatStock). Fake data: the made-up shop of src/test/shop-lists.ts.
import { createTranslator } from "use-intl/core";
import { afterEach, describe, expect, it } from "vitest";

import { Decimal } from "@/lib/decimal";
import { formatStock } from "@/lib/format";
import { MESSAGES } from "@/i18n/language";
import { DAWA, DAWA_LAPTOP } from "@/test/devices";
import {
  BAG_SOLD,
  DIP_LOT,
  PUMBA,
  PUMBA_KILO,
  PUMBA_STOCK,
} from "@/test/shop-lists";

import { baseWords, stockOf, stockUnits } from "./stock";
import { closeShopDatabases, shopDatabase } from "./this-shop";

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

const VYAKULA = "019a5e00-0000-7000-8000-0000000003a1";

// Pumba's bag of 50 kg, beside its kilo.
const PUMBA_BAG = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-0000000003a2",
  name: "Mfuko 50 kg",
  word_one: "mfuko",
  word_many: "mifuko",
  factor: "50.000",
  is_weighed: false,
  is_default: false,
};

// A tick dip that tracks batches, in litres, on the laptop, with two lots on Dawa's shelf.
const DIP = {
  ...PUMBA,
  id: DIP_LOT.product,
  name: "Dawa ya kuogesha",
  base_unit: "L",
  tracks_batches: true,
};

afterEach(async () => {
  await db().delete();
  closeShopDatabases();
});

describe("stockOf", () => {
  it("gives E1's 1,335.5 kg of pumba on Dawa", async () => {
    await db().product.put(PUMBA);
    await db().stock_balance.put(PUMBA_STOCK);

    const stock = await stockOf(db(), PUMBA.id, DAWA.id);

    expect(stock?.toString()).toBe("1335.5");
  });

  it("adds up a drug's lots on the side", async () => {
    await db().product.put(DIP);
    await db().stock_balance.bulkPut([
      {
        ...PUMBA_STOCK,
        id: "019a5e00-0000-7000-8000-0000000003b1",
        product: DIP.id,
        batch: DIP_LOT.id,
        quantity: "12.000",
      },
      {
        ...PUMBA_STOCK,
        id: "019a5e00-0000-7000-8000-0000000003b2",
        product: DIP.id,
        batch: "019a5e00-0000-7000-8000-0000000003b3",
        quantity: "4.500",
      },
    ]);

    expect((await stockOf(db(), DIP.id, DAWA.id))?.toString()).toBe("16.5");
  });

  it("leaves out another side's total", async () => {
    // Pumba is on both shelves: the Dawa laptop counts Dawa's, never Vyakula's 200 kg.
    await db().product.put(PUMBA);
    await db().stock_balance.bulkPut([
      PUMBA_STOCK,
      {
        ...PUMBA_STOCK,
        id: "019a5e00-0000-7000-8000-0000000003b4",
        side: VYAKULA,
        quantity: "200.000",
      },
    ]);

    expect((await stockOf(db(), PUMBA.id, DAWA.id))?.toString()).toBe("1335.5");
    expect((await stockOf(db(), PUMBA.id, VYAKULA))?.toString()).toBe("200");
  });

  it("gives 0 for a product on sale with no total yet, and nothing for one the laptop doesn't sell", async () => {
    // A product never delivered has no total: 0, which the counter writes "kilo 0". An archived product is not
    // in the laptop's list, though its total stays (STK-2): it has no stock to show at all.
    await db().product.put(PUMBA);
    await db().stock_balance.put({
      ...PUMBA_STOCK,
      id: "019a5e00-0000-7000-8000-0000000003b5",
      product: DIP.id,
    });

    expect((await stockOf(db(), PUMBA.id, VYAKULA))?.toString()).toBe("0");
    expect(await stockOf(db(), DIP.id, DAWA.id)).toBeUndefined();
  });
});

describe("stockOf with a sale the server hasn't counted yet (SALE-4)", () => {
  /** A line of a sale made on this laptop: a bag of pumba off Dawa's shelf, unless a test says otherwise. */
  const sold = (id: string, change: Partial<typeof BAG_SOLD> = {}) =>
    db().pending_effects.add({
      ...BAG_SOLD,
      ...change,
      id,
      document_id: "019a5e00-0000-7000-8000-0000000003d1",
      posted_seq: null,
    });

  it("shows a bag less the moment it is sold: 26 bags become 25", async () => {
    await db().product.put(PUMBA);
    await db().stock_balance.put(PUMBA_STOCK);
    await sold("019a5e00-0000-7000-8000-0000000003d2");

    // 1,335.5 − 50: the server's last count, and the sale on top.
    const stock = await stockOf(db(), PUMBA.id, DAWA.id);
    expect(stock?.toString()).toBe("1285.5");
  });

  it("takes off every line, exactly: 0.1 and 0.2 are 0.3", async () => {
    await db().product.put(PUMBA);
    await db().stock_balance.put({ ...PUMBA_STOCK, quantity: "1.000" });
    await sold("019a5e00-0000-7000-8000-0000000003d3", { quantity: "-0.100" });
    await sold("019a5e00-0000-7000-8000-0000000003d4", { quantity: "-0.200" });

    // big.js, never a float, which would say 0.7000000000000001 for some sums (rule 3).
    const stock = await stockOf(db(), PUMBA.id, DAWA.id);
    expect(stock?.toString()).toBe("0.7");
  });

  it("leaves another side's and another product's stock alone", async () => {
    await db().product.bulkPut([PUMBA, DIP]);
    await db().stock_balance.put(PUMBA_STOCK);
    await sold("019a5e00-0000-7000-8000-0000000003d5", { side: VYAKULA });
    await sold("019a5e00-0000-7000-8000-0000000003d6", { product: DIP.id });

    expect((await stockOf(db(), PUMBA.id, DAWA.id))?.toString()).toBe("1335.5");
  });

  it("goes below 0 for a product with no total yet, as a real sale is never stopped (D10)", async () => {
    await db().product.put(PUMBA);
    await sold("019a5e00-0000-7000-8000-0000000003d7");

    expect((await stockOf(db(), PUMBA.id, DAWA.id))?.toString()).toBe("-50");
  });
});

describe("a lot's stock", () => {
  it("is found by the lot, for a sale that picks the soonest expiry (SALE-8)", async () => {
    // The drawer is searched by batch, so a sale asks for one lot's totals without reading the product's.
    await db().stock_balance.bulkPut([
      PUMBA_STOCK,
      {
        ...PUMBA_STOCK,
        id: "019a5e00-0000-7000-8000-0000000003c1",
        product: DIP.id,
        batch: DIP_LOT.id,
        quantity: "12.000",
      },
    ]);

    const totals = await db()
      .stock_balance.where("batch")
      .equals(DIP_LOT.id)
      .toArray();

    expect(totals.map((total) => total.quantity)).toEqual(["12.000"]);
  });
});

describe("the words stock is written in", () => {
  const sw = createTranslator({ locale: "sw", messages: MESSAGES.sw });
  const en = createTranslator({ locale: "en", messages: MESSAGES.en });

  it("writes E1's stock in the product's vipimo, biggest first, the kilo itself left to the base unit", () => {
    // The kilo is the base unit sold as it is (factor 1): counted as a kipimo, 35.5 kg would read "kilo 35 +
    // kilo 0.5".
    const units = stockUnits([PUMBA_KILO, PUMBA_BAG]);
    expect(units.map((unit) => unit.factor.toString())).toEqual(["50"]);

    const write = (part: { count: string; unit: string }) =>
      sw("stock.part", part);
    expect(
      formatStock(new Decimal("1335.5"), units, baseWords("kg", sw), write),
    ).toBe("mifuko 26 + kilo 35.5");
    expect(
      formatStock(new Decimal("50"), units, baseWords("kg", sw), write),
    ).toBe("mfuko 1");
  });

  it("gives each base unit one word for one and one for many, in both books", () => {
    expect(baseWords("pcs", sw)).toEqual({ one: "kipande", many: "vipande" });
    expect(baseWords("kg", sw)).toEqual({ one: "kilo", many: "kilo" });
    expect(baseWords("L", sw)).toEqual({ one: "lita", many: "lita" });
    expect(baseWords("m", sw)).toEqual({ one: "mita", many: "mita" });
    expect(baseWords("pcs", en)).toEqual({ one: "piece", many: "pieces" });
    expect(baseWords("kg", en)).toEqual({ one: "kg", many: "kg" });
    expect(baseWords("L", en)).toEqual({ one: "litre", many: "litres" });
    expect(baseWords("m", en)).toEqual({ one: "metre", many: "metres" });
  });
});
