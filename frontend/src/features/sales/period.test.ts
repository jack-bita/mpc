// period.test.ts — the periods Mauzo shows (SALE-17): read from the address, moved by ‹ ›, and turned into another kind by
// the sheet. A day to come, or a typo, never opens one.
import { describe, expect, it } from "vitest";

import {
  datesFrom,
  isMovable,
  type Period,
  periodAfter,
  periodBefore,
  periodFrom,
  periodOf,
  periodPage,
  spanOf,
} from "./period";

const TODAY = "2026-12-23";

/** The period an address opens, on a page opened today. */
const opened = (search: string, openedOn = TODAY, today = TODAY) =>
  periodFrom(new URLSearchParams(search), openedOn, today);

const day = (text: string): Period => ({ kind: "day", day: text });
const month = (text: string): Period => ({ kind: "month", month: text });
const year = (text: string): Period => ({ kind: "year", year: text });
const dates = (first: string, last: string): Period => ({
  kind: "dates",
  first,
  last,
});

describe("the period in the address", () => {
  it.each([
    ["", day(TODAY)],
    ["day=2026-12-21", day("2026-12-21")],
    ["month=2026-11", month("2026-11")],
    // This month and this year, though their last days haven't come.
    ["month=2026-12", month("2026-12")],
    ["year=2026", year("2026")],
    ["first=2026-12-01&last=2026-12-23", dates("2026-12-01", "2026-12-23")],
    // The same date in both is one day, which shows its sales.
    ["first=2026-12-21&last=2026-12-21", day("2026-12-21")],
  ])("opens %s", (search, period) => {
    expect(opened(search)).toEqual(period);
  });

  it.each([
    "day=2026-12-24",
    "day=2026-02-31",
    "month=2027-01",
    "month=2026-13",
    "month=1999-12",
    "year=2027",
    "year=1999",
    "year=26",
    "first=2026-12-01",
    "first=2026-12-23&last=2026-12-01",
    "first=2026-12-01&last=2026-12-24",
    "first=2025-01-01&last=2026-12-23",
  ])("opens today for %s: one to come, too long, or none at all", (search) => {
    expect(opened(search)).toEqual(day(TODAY));
  });

  it("opens the day the page opened on, unless the phone's date ran ahead of the server's", () => {
    expect(opened("", "2026-12-22")).toEqual(day("2026-12-22"));
    expect(opened("", "2026-12-24")).toEqual(day(TODAY));
  });

  it("is written so that it opens the same period again", () => {
    for (const period of [
      day("2026-12-21"),
      month("2026-11"),
      year("2025"),
      dates("2026-12-01", "2026-12-20"),
    ]) {
      const page = periodPage(period);
      expect(page).toMatch(/^\/sales\/\?/);
      expect(opened(page.split("?")[1]!)).toEqual(period);
    }
  });
});

describe("the days of a period", () => {
  it.each([
    [day("2026-12-21"), "2026-12-21", "2026-12-21"],
    [month("2026-11"), "2026-11-01", "2026-11-30"],
    [month("2028-02"), "2028-02-01", "2028-02-29"],
    [year("2026"), "2026-01-01", "2026-12-31"],
    [dates("2026-12-01", "2026-12-20"), "2026-12-01", "2026-12-20"],
  ])("runs %o from %s to %s", (period, first, last) => {
    expect(spanOf(period)).toEqual({ first, last });
  });
});

describe("‹ ›", () => {
  it.each([
    [day("2027-01-01"), day("2026-12-31")],
    [month("2027-01"), month("2026-12")],
    [year("2027"), year("2026")],
  ])("moves %o by one of its own kind", (after, before) => {
    if (!isMovable(after) || !isMovable(before)) throw new Error("not movable");
    expect(periodBefore(after)).toEqual(before);
    expect(periodAfter(before)).toEqual(after);
  });

  it("has nothing to move chosen dates by", () => {
    expect(isMovable(dates("2026-12-01", "2026-12-20"))).toBe(false);
  });
});

describe("another kind of period, picked in the sheet", () => {
  it.each([
    // From a day, its own month and year.
    ["month", day("2026-11-14"), month("2026-11")],
    ["year", day("2025-11-14"), year("2025")],
    // Back to a day: the period's last, never one to come.
    ["day", month("2026-11"), day("2026-11-30")],
    ["day", month("2026-12"), day(TODAY)],
    ["day", year("2026"), day(TODAY)],
    ["month", year("2026"), month("2026-12")],
    ["month", dates("2026-10-20", "2026-11-05"), month("2026-11")],
    // The same kind again changes nothing.
    ["month", month("2026-03"), month("2026-03")],
  ] as const)("makes a %s of %o", (kind, from, to) => {
    expect(periodOf(kind, from, TODAY)).toEqual(to);
  });

  it.each([
    // A day starts the boxes at its month's first day: the days so far is what is asked for most.
    [day(TODAY), "2026-12-01", TODAY],
    [month("2026-11"), "2026-11-01", "2026-11-30"],
    // A month or a year that isn't over ends today.
    [month("2026-12"), "2026-12-01", TODAY],
    [year("2026"), "2026-01-01", TODAY],
    [dates("2026-10-20", "2026-11-05"), "2026-10-20", "2026-11-05"],
  ])(
    "starts the two date boxes, from %o, at %s and %s",
    (from, first, last) => {
      expect(datesFrom(from, TODAY)).toEqual({ first, last });
    },
  );
});
