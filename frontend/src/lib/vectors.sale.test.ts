// vectors.sale.test.ts — a sale's sums give every answer in shared/test-vectors/sale.json, the same
// file backend/tests/test_vectors.py runs against Python's calculations (SALE-1, 03 §8).
//
// The counter works a sale out offline and the server works it out again: if the two differ by one
// shilling, the sale is flagged as a total mismatch (SALE-2). So every case lives in the shared book,
// never in one side's tests alone. The file pins the kilo line 0.35 × 1,310 = 458.5 → 459, which floats
// make 458.4999… → 458, and each line rounded before the lines are added.
import { describe, expect, it } from "vitest";

import { casesIn } from "@/test/vectors";

import { Decimal, moneyText } from "./decimal";
import { lineSums, priceCheck, saleTotals } from "./sale";

interface LineCase {
  quantity: string;
  list_price: string;
  // null is an empty floor: no bargaining (02 §9).
  floor_price: string | null;
  unit_price: string;
  expect: {
    list_amount: string;
    line_total: string;
    discount: string;
    check: string;
  };
}

interface SaleCase {
  name: string;
  step: string;
  lines: LineCase[];
  paid: string;
  expect: {
    list_total: string;
    discount_total: string;
    total: string;
    paid: string;
    credit: string;
  };
}

describe("the shared sale answers", () => {
  // $name: each case's name becomes its test's name, so a failure names the case.
  it.each(casesIn<SaleCase>("sale.json"))("$name", (vector) => {
    const step = new Decimal(vector.step);
    // One case is one sale: each line's sums and price check, then the sale's totals from those very
    // lines, as SALE-3's counter will call them.
    const lines = vector.lines.map((line) => {
      const listPrice = new Decimal(line.list_price);
      const unitPrice = new Decimal(line.unit_price);
      const floorPrice =
        line.floor_price === null ? null : new Decimal(line.floor_price);
      const sums = lineSums(
        new Decimal(line.quantity),
        listPrice,
        unitPrice,
        step,
      );

      // As text, as Python does: two places, never "-0.00".
      expect({
        list_amount: moneyText(sums.listAmount),
        line_total: moneyText(sums.lineTotal),
        discount: moneyText(sums.discount),
        check: priceCheck(listPrice, floorPrice, unitPrice),
      }).toEqual(line.expect);
      return sums;
    });

    const totals = saleTotals(lines, new Decimal(vector.paid));

    expect({
      list_total: moneyText(totals.listTotal),
      discount_total: moneyText(totals.discountTotal),
      total: moneyText(totals.total),
      paid: moneyText(totals.paid),
      credit: moneyText(totals.credit),
    }).toEqual(vector.expect);
  });
});
