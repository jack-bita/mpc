// cash.test.ts — the cash given against the sale's Jumla (SALE-3): the change, what is still owed, and what isn't an
// amount. Fake data: every amount is made up.
import { describe, expect, it } from "vitest";

import { Decimal } from "@/lib/decimal";

import { cashBack } from "./cash";

const JUMLA = new Decimal("67800");

describe("the cash given", () => {
  it("gives the change when it is more than the Jumla: 70,000 for 67,800 is 2,200", () => {
    const back = cashBack("70000", JUMLA);
    expect(back?.kind).toBe("change");
    expect(back?.kind === "change" && back.amount.toString()).toBe("2200");
  });

  it("gives no change for the very Jumla", () => {
    const back = cashBack("67800", JUMLA);
    expect(back?.kind === "change" && back.amount.toString()).toBe("0");
  });

  it("says what is still owed when it is less: 66,600 for 67,800 is 1,200", () => {
    const back = cashBack("66600", JUMLA);
    expect(back?.kind).toBe("short");
    expect(back?.kind === "short" && back.amount.toString()).toBe("1200");
  });

  it("reads a comma between thousands, as people write 70,000", () => {
    const back = cashBack("70,000", JUMLA);
    expect(back?.kind === "change" && back.amount.toString()).toBe("2200");
  });

  it("is nothing while the box is empty", () => {
    expect(cashBack("", JUMLA)).toBeUndefined();
    expect(cashBack("  ", JUMLA)).toBeUndefined();
  });

  it.each(["70000.50", "-70000", "70k", "7,0000", ",700", "1234567890123"])(
    "refuses %j",
    (typed) => {
      expect(cashBack(typed, JUMLA)).toEqual({ kind: "invalid" });
    },
  );
});
