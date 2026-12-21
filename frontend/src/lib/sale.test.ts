// sale.test.ts — a sale's sums on the device (SALE-1): E2, the kilo line, credit, and the wrong inputs,
// with the names of the server's tests (backend/apps/sales/tests/test_calculations.py). The answers both
// sides must agree on are in the shared answer book (vectors.sale.test.ts).
import type Big from "big.js";
import { describe, expect, it } from "vitest";

import { Decimal, moneyText } from "./decimal";
import { type LineSums, lineSums, priceCheck, saleTotals } from "./sale";

const tz = (text: string) => new Decimal(text);
const ONE = tz("1");
// A line at the top of a money column: two of them add up past it.
const BIG_LINE: LineSums = {
  listAmount: tz("999999999999.00"),
  lineTotal: tz("999999999999.00"),
  discount: tz("0.00"),
};
const texts = (sums: LineSums) => ({
  listAmount: moneyText(sums.listAmount),
  lineTotal: moneyText(sums.lineTotal),
  discount: moneyText(sums.discount),
});

describe("a sale's sums", () => {
  it("e2 bargain allowed", () => {
    // E2: a bag lists at 65,000, floor 60,000. At 61,000 the bargain is allowed; the 4,000 is kept.
    expect(texts(lineSums(ONE, tz("65000"), tz("61000"), ONE))).toEqual({
      listAmount: "65000.00",
      lineTotal: "61000.00",
      discount: "4000.00",
    });
    expect(priceCheck(tz("65000"), tz("60000"), tz("61000"))).toBe("bargained");
  });

  it("e2 below floor needs approval", () => {
    expect(priceCheck(tz("65000"), tz("60000"), tz("59000"))).toBe(
      "below_floor",
    );
    // The floor itself is still a bargain: "down to the floor" (02 §6).
    expect(priceCheck(tz("65000"), tz("60000"), tz("60000"))).toBe("bargained");
  });

  it("no floor means no bargaining", () => {
    expect(priceCheck(tz("65000"), null, tz("65000"))).toBe("list");
    expect(priceCheck(tz("65000"), null, tz("64999"))).toBe("below_floor");
  });

  it("weighed line rounded half up", () => {
    // 0.35 kg × 1,310 = 458.5 → 459, where floats give 458.4999… → 458; the discount is 31, whole.
    expect(texts(lineSums(tz("0.35"), tz("1400"), tz("1310"), ONE))).toEqual({
      listAmount: "490.00",
      lineTotal: "459.00",
      discount: "31.00",
    });
  });

  it("list minus discount is total", () => {
    // Jack's A (02 v1.83), over a grid of weighed and counted quantities, prices and the steps a shop
    // may choose: on every line and every sale, list − discount = total, in whole shillings.
    const quantities = ["0.001", "0.35", "0.333", "1", "2.675", "12.5", "50"];
    const prices = ["0", "1", "999", "1310", "1400", "61000", "65000"];
    for (const step of ["1", "50", "100"]) {
      const sums: LineSums[] = [];
      for (const quantity of quantities)
        for (const list of prices)
          for (const unit of prices) {
            const line = lineSums(tz(quantity), tz(list), tz(unit), tz(step));
            expect(
              line.listAmount.minus(line.discount).eq(line.lineTotal),
            ).toBe(true);
            expect(line.discount.round(0).eq(line.discount)).toBe(true);
            sums.push(line);
          }
      const totals = saleTotals(sums, tz("0"));
      expect(
        totals.listTotal.minus(totals.discountTotal).eq(totals.total),
      ).toBe(true);
      // Each line rounded first, then added: the total is its lines' sum, never rounded again.
      const added = sums.reduce<Big>(
        (sum, line) => sum.plus(line.lineTotal),
        tz("0"),
      );
      expect(totals.total.eq(added)).toBe(true);
    }
  });

  it("credit is what is not paid", () => {
    // The story: a bag at 61,000 and 0.35 kg at 1,310; 40,000 paid in cash, the rest on credit.
    const totals = saleTotals(
      [
        lineSums(ONE, tz("65000"), tz("61000"), ONE),
        lineSums(tz("0.35"), tz("1400"), tz("1310"), ONE),
      ],
      tz("40000"),
    );
    expect([totals.total, totals.paid, totals.credit].map(moneyText)).toEqual([
      "61459.00",
      "40000.00",
      "21459.00",
    ]);
  });

  it.each<[string, () => unknown]>([
    ["quantity zero", () => lineSums(tz("0"), ONE, ONE, ONE)],
    ["quantity below zero", () => lineSums(tz("-1"), ONE, ONE, ONE)],
    ["list price below zero", () => lineSums(ONE, tz("-1"), ONE, ONE)],
    ["unit price below zero", () => lineSums(ONE, ONE, tz("-1"), ONE)],
    ["step zero", () => lineSums(ONE, ONE, ONE, tz("0"))],
    ["floor above list", () => priceCheck(tz("100"), tz("120"), tz("110"))],
    ["floor below zero", () => priceCheck(tz("100"), tz("-1"), tz("110"))],
    ["paid below zero", () => saleTotals([], tz("-1"))],
    ["paid above total", () => saleTotals([], ONE)],
    // More places than the column holds: the laptop and the server could work it out differently.
    [
      "quantity finer than its column",
      () => lineSums(tz("0.0005"), ONE, ONE, ONE),
    ],
    ["price finer than a cent", () => lineSums(ONE, tz("1.005"), ONE, ONE)],
    [
      "agreed price finer than a cent",
      () => priceCheck(ONE, null, tz("0.995")),
    ],
    ["paid finer than a cent", () => saleTotals([], tz("0.001"))],
    // Past the column: 999,999,999,999.99 rounds to 1,000,000,000,000.00, fifteen digits.
    [
      "line past the column",
      () => lineSums(ONE, tz("999999999999.99"), ONE, ONE),
    ],
    ["sale past the column", () => saleTotals([BIG_LINE, BIG_LINE], tz("0"))],
  ])("wrong inputs raise: %s", (_, call) => {
    // A wrong input is a bug in the caller, never a person's mistake: a RangeError, with no code.
    expect(call).toThrow(RangeError);
  });

  it("whole amounts with extra zeros kept", () => {
    // 40000.000 is whole, so it is kept as 40000.00 (MONEY-1's review), as the server keeps it.
    const totals = saleTotals(
      [lineSums(tz("1.0000"), tz("40000.000"), tz("40000"), ONE)],
      tz("40000.000"),
    );
    expect([totals.total, totals.paid, totals.credit].map(moneyText)).toEqual([
      "40000.00",
      "40000.00",
      "0.00",
    ]);
  });

  it.each<[string, () => unknown]>([
    ["quantity", () => lineSums(0.35 as unknown as Big, ONE, ONE, ONE)],
    ["price", () => lineSums(ONE, 1400 as unknown as Big, ONE, ONE)],
    ["paid", () => saleTotals([], 0 as unknown as Big)],
  ])("float refused: %s", (_, call) => {
    // A JavaScript number has already lost the exact value (0.35 is 0.34999…): big.js's strict mode
    // refuses it, as the server refuses a float (ADR-0024).
    expect(call).toThrow(TypeError);
  });
});
