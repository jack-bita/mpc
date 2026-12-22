// lines.test.ts — a sale's lines and their sums on the Uza screen (SALE-3): adding a kipimo, the same one again, a
// price pulled mid-sale, the quantities this version takes, and the total by SALE-1's sums with the shop's step.
// Fake data: every price is made up.
import { describe, expect, it } from "vitest";

import { Decimal } from "@/lib/decimal";
import type { PriceRow, SellingUnitRow } from "@/offline/db";
import { KILO_1400, PUMBA, PUMBA_KILO } from "@/test/shop-lists";

import { addOne, type SaleLine, stepOf, wholeQuantity, workOut } from "./lines";

const PUMBA_BAG: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000301",
  name: "Mfuko 50 kg",
  factor: "50.000",
};
const BAG_65000: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000302",
  selling_unit: PUMBA_BAG.id,
  retail: "65000.00",
};
const ONE = new Decimal("1");

/** The lines after adding each of `units`, in turn, at its price. */
function added(...units: [SellingUnitRow, PriceRow][]): SaleLine[] {
  return units.reduce<SaleLine[]>(
    (lines, [unit, price]) => addOne(lines, PUMBA, unit, price).lines,
    [],
  );
}

describe("adding", () => {
  it("adds a kipimo as a new line of 1, and says which", () => {
    const { lines, changed } = addOne([], PUMBA, PUMBA_BAG, BAG_65000);

    expect(lines).toHaveLength(1);
    expect(lines[0]).toMatchObject({ unit: PUMBA_BAG, quantity: "1" });
    expect(changed).toBe(lines[0]?.id);
  });

  it("adds 1 to the line of the same kipimo, so a bag scanned twice is 2", () => {
    const lines = added([PUMBA_BAG, BAG_65000], [PUMBA_KILO, KILO_1400]);
    const again = addOne(lines, PUMBA, PUMBA_BAG, BAG_65000);

    expect(again.lines.map((line) => line.quantity)).toEqual(["2", "1"]);
    expect(again.changed).toBe(lines[0]?.id);
  });

  it("starts a new line when the kipimo's price changed since: a line never holds two prices", () => {
    // A pull brought the kilo at 1,450 while the sale was open: the first kilo stays at the 1,400 the customer heard.
    const kilo1450: PriceRow = {
      ...KILO_1400,
      id: "019a5e00-0000-7000-8000-000000000303",
      retail: "1450.00",
    };
    const lines = added([PUMBA_KILO, KILO_1400], [PUMBA_KILO, kilo1450]);

    expect(lines.map((line) => [line.price.retail, line.quantity])).toEqual([
      ["1400.00", "1"],
      ["1450.00", "1"],
    ]);
  });

  it("makes a line typed empty 1 again, and never passes 99,999", () => {
    const [first] = added([PUMBA_BAG, BAG_65000]);
    if (first === undefined) throw new Error("no line");
    const empty = addOne(
      [{ ...first, quantity: "" }],
      PUMBA,
      PUMBA_BAG,
      BAG_65000,
    );
    const most = addOne(
      [{ ...first, quantity: "99999" }],
      PUMBA,
      PUMBA_BAG,
      BAG_65000,
    );

    expect(empty.lines[0]?.quantity).toBe("1");
    expect(most.lines[0]?.quantity).toBe("99999");
  });
});

describe("the quantities this version takes", () => {
  it("takes a whole number from 1 to 99,999", () => {
    expect(wholeQuantity("1")?.toString()).toBe("1");
    expect(wholeQuantity("99999")?.toString()).toBe("99999");
  });

  it.each(["", "0", "100000", "-1", "2.5", "1e3", " 2", "2 ", "abc"])(
    "refuses %j",
    (typed) => {
      expect(wholeQuantity(typed)).toBeUndefined();
    },
  );
});

describe("the sums", () => {
  it("adds the story's bag and two kilos to 67,800", () => {
    const lines = added([PUMBA_BAG, BAG_65000], [PUMBA_KILO, KILO_1400]);
    const twoKilos = lines.map((line) =>
      line.unit.id === PUMBA_KILO.id ? { ...line, quantity: "2" } : line,
    );

    const worked = workOut(twoKilos, ONE);

    expect(
      twoKilos.map((line) => worked.lines.get(line.id)?.lineTotal.toString()),
    ).toEqual(["65000", "2800"]);
    expect(worked.total?.toString()).toBe("67800");
  });

  it("rounds each line to the shop's step: with a step of 50, 3 × 1,310 is 3,950", () => {
    // 3,930 is 78.6 steps of 50: half up, 79 steps.
    const price: PriceRow = { ...KILO_1400, retail: "1310.00" };
    const lines = added([PUMBA_KILO, price]).map((line) => ({
      ...line,
      quantity: "3",
    }));

    expect(workOut(lines, new Decimal("50")).total?.toString()).toBe("3950");
  });

  it("gives no total while a line's quantity isn't a number", () => {
    const lines = added([PUMBA_BAG, BAG_65000], [PUMBA_KILO, KILO_1400]);
    const typing = lines.map((line, at) =>
      at === 1 ? { ...line, quantity: "" } : line,
    );

    const worked = workOut(typing, ONE);

    expect(worked.lines.get(typing[1]?.id ?? "")).toBeUndefined();
    expect(worked.lines.get(typing[0]?.id ?? "")?.lineTotal.toString()).toBe(
      "65000",
    );
    expect(worked.total).toBeUndefined();
  });

  it("is 0 for a sale with no lines", () => {
    expect(workOut([], ONE).total?.toString()).toBe("0");
  });
});

describe("the shop's rounding step, as the laptop holds it", () => {
  it.each(["1.00", "50", "0.50", "100.00"])("takes %s", (stored) => {
    expect(stepOf(stored)?.eq(new Decimal(stored))).toBe(true);
  });

  // A damaged row must never stop the screen: no step, so no sums, as a damaged block rule reads as off.
  it.each(["0", "0.00", "-50", "0.001", "abc", "", " 50", "1e2"])(
    "refuses %j",
    (stored) => {
      expect(stepOf(stored)).toBeUndefined();
    },
  );
});
