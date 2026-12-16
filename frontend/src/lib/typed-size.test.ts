// typed-size.test.ts — a size as a person types it, "50" or "0.5", read as more than nothing with three places at most.
import { describe, expect, it } from "vitest";

import { typedSize } from "./typed-size";

describe("a size as it is typed", () => {
  it.each([
    ["50", "50"],
    [" 50 ", "50"],
    ["0.5", "0.5"],
    ["0.25", "0.25"],
    ["0.125", "0.125"],
    ["1", "1"],
    ["99999999999.999", "99999999999.999"],
  ])("takes %s", (typed, size) => {
    expect(typedSize(typed)).toBe(size);
  });

  it.each([
    [""],
    ["0"],
    ["0.000"],
    ["-5"],
    ["0.1234"],
    ["1,000"],
    ["0,5"],
    [".5"],
    ["5."],
    ["100000000000"],
    ["kilo hamsini"],
    ["50kg"],
  ])("refuses %s", (typed) => {
    expect(typedSize(typed)).toBeNull();
  });
});
