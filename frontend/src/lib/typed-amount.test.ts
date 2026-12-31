// typed-amount.test.ts — an amount as a person types it, "10,000", "10 000" or "10000", read as whole shillings above 0;
// and cash counted, where 0 is an amount too (CASH-1).
import { describe, expect, it } from "vitest";

import { typedAmount, typedCash } from "./typed-amount";

describe("an amount as it is typed", () => {
  it.each([
    ["5000", "5000"],
    ["5,000", "5000"],
    ["5 000", "5000"],
    [" 5000 ", "5000"],
    ["1,000,000", "1000000"],
    ["007", "007"],
  ])("takes %s", (typed, digits) => {
    expect(typedAmount(typed)).toBe(digits);
  });

  it.each([
    [""],
    ["0"],
    ["000"],
    ["-500"],
    ["5000.50"],
    ["5.000"],
    ["5,00"],
    ["50,00,000"],
    ["elfu tano"],
    ["5000/="],
  ])("refuses %s", (typed) => {
    expect(typedAmount(typed)).toBeNull();
  });
});

describe("cash counted, as it is typed", () => {
  it.each([
    ["20000", "20000"],
    ["20,000", "20000"],
    ["20 000", "20000"],
    // An empty drawer, counted: 0 is what lies in it.
    ["0", "0"],
    ["000", "0"],
    ["007", "7"],
    // The most a money column holds: twelve digits.
    ["999,999,999,999", "999999999999"],
  ])("takes %s", (typed, digits) => {
    expect(typedCash(typed)).toBe(digits);
  });

  it.each([
    // Never 0: a box nobody filled is a drawer nobody counted.
    [""],
    [" "],
    ["-500"],
    ["20000.50"],
    ["20,00"],
    ["elfu ishirini"],
    ["1000000000000"],
  ])("refuses %s", (typed) => {
    expect(typedCash(typed)).toBeNull();
  });
});
