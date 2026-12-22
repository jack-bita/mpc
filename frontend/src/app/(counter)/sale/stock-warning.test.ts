// stock-warning.test.ts — which products a sale takes more of than this side's shelf holds (SALE-3, ADR-0010): each
// line's base quantity, added up per product. Fake data: every product and number is made up.
import { describe, expect, it } from "vitest";

import { Decimal } from "@/lib/decimal";
import { KILO_1400, PUMBA, PUMBA_KILO } from "@/test/shop-lists";

import { addOne, type SaleLine } from "./lines";
import { type LineStock, overStock } from "./stock-warning";
import { BAG_65000, PUMBA_BAG } from "./test-shop";

/** Pumba's stock on Dawa: 1,335.5 kg, mifuko 26 + kilo 35.5. */
const STOCK = new Map<string, LineStock>([
  [
    PUMBA.id,
    {
      stock: new Decimal("1335.5"),
      units: [PUMBA_BAG, PUMBA_KILO],
      tracksBatches: false,
    },
  ],
]);

/** A sale of `bags` bags and `kilos` kilos of pumba. */
function sale(bags: string, kilos: string): SaleLine[] {
  const withBag = addOne([], PUMBA, PUMBA_BAG, BAG_65000).lines;
  const both = addOne(withBag, PUMBA, PUMBA_KILO, KILO_1400).lines;
  return both.map((line) => ({
    ...line,
    quantity: line.unit.id === PUMBA_BAG.id ? bags : kilos,
  }));
}

describe("taking more than the stock", () => {
  it("warns of 30 bags: 1,500 kg, more than 1,335.5", () => {
    expect(overStock(sale("30", "1"), STOCK)).toEqual(new Set([PUMBA.id]));
  });

  it("adds a product's lines together: 26 bags and 36 kilos are 1,336 kg, half a kilo too many", () => {
    expect(overStock(sale("26", "36"), STOCK)).toEqual(new Set([PUMBA.id]));
  });

  it("is quiet below the stock: 26 bags and 35 kilos, 1,335 kg, fit in 1,335.5", () => {
    expect(overStock(sale("26", "35"), STOCK)).toEqual(new Set());
  });

  it("is quiet for exactly the stock: 26 bags and 35 kilos take all of 1,335 kg", () => {
    // The very edge: taking all the shelf holds leaves 0, no shortfall. Only more than the stock warns.
    const exactly = new Map<string, LineStock>([
      [
        PUMBA.id,
        {
          stock: new Decimal("1335"),
          units: [PUMBA_BAG, PUMBA_KILO],
          tracksBatches: false,
        },
      ],
    ]);
    expect(overStock(sale("26", "35"), exactly)).toEqual(new Set());
  });

  it("counts a line typed empty as none", () => {
    expect(overStock(sale("", "35"), STOCK)).toEqual(new Set());
  });

  it("warns of any sale from a shelf below 0", () => {
    const below = new Map([
      [
        PUMBA.id,
        { stock: new Decimal("-20"), units: [], tracksBatches: false },
      ],
    ]);
    expect(overStock(sale("1", "1"), below)).toEqual(new Set([PUMBA.id]));
  });

  it("says nothing of a product whose stock isn't read yet", () => {
    expect(overStock(sale("30", "1"), new Map())).toEqual(new Set());
  });
});
