// typed-size.test.ts — a size as a person types it, "50" or "0.5", read as more than nothing with three places at most.
import { describe, expect, it } from "vitest";

import { typedLevel, typedSize } from "./typed-size";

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

describe("a reorder level as it is typed (CAT-11)", () => {
  it.each([
    ["5", "5"],
    [" 2.5 ", "2.5"],
    ["0", "0"],
  ])("takes %s, 0 too: when it runs out", (typed, level) => {
    expect(typedLevel(typed)).toBe(level);
  });

  it.each([["-1"], ["1,5"], ["0.1234"], ["tano"], [""]])(
    "refuses %s",
    (typed) => {
      expect(typedLevel(typed)).toBeNull();
    },
  );
});
