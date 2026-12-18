// prices.test.ts — a kipimo's price on a day, worked out on the laptop as the server's price_on gives it
// (CAT-6, 02 §6): tomorrow's price counts from the shop's midnight, with no sync.
import { describe, expect, it } from "vitest";

import type { components } from "@/api/schema";
import { KILO_1400, PUMBA_KILO } from "@/test/shop-lists";

import { priceOn } from "./prices";
import { shopToday } from "./rules";

type PriceRow = components["schemas"]["PriceRecord"];

// Pumba's kilo: 1,300 from 1 November, 1,400 from 1 December (KILO_1400), and 1,450 to come on 19 December.
const KILO_1300: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000210",
  retail: "1300.00",
  effective_from: "2026-11-01",
};
const KILO_1450: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000211",
  retail: "1450.00",
  effective_from: "2026-12-19",
};
// Another kipimo of Pumba, the bag, with a price of its own from 1 December.
const BAG_65000: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000212",
  selling_unit: "019a5e00-0000-7000-8000-000000000213",
  retail: "65000.00",
};
const KILO_ROWS = [KILO_1300, KILO_1400, KILO_1450, BAG_65000];

describe("a kipimo's price on a day", () => {
  it("is the one that started last by that day", () => {
    expect(priceOn(KILO_ROWS, PUMBA_KILO.id, "2026-12-18")).toEqual(KILO_1400);
  });

  it("counts from its first day, and the one before stops", () => {
    expect(priceOn(KILO_ROWS, PUMBA_KILO.id, "2026-12-01")).toEqual(KILO_1400);
    expect(priceOn(KILO_ROWS, PUMBA_KILO.id, "2026-11-30")).toEqual(KILO_1300);
  });

  it("switches to tomorrow's price at the shop's midnight, not the laptop's", () => {
    // 18 December, 23:59 in Arusha is 20:59 UTC; a minute later the shop's day is the 19th, whatever
    // zone the laptop's clock is set to.
    const lastMinute = Date.parse("2026-12-18T20:59:00Z");
    const midnight = Date.parse("2026-12-18T21:00:00Z");
    const zone = "Africa/Dar_es_Salaam";

    expect(
      priceOn(KILO_ROWS, PUMBA_KILO.id, shopToday(zone, lastMinute))?.retail,
    ).toBe("1400.00");
    expect(
      priceOn(KILO_ROWS, PUMBA_KILO.id, shopToday(zone, midnight))?.retail,
    ).toBe("1450.00");
  });

  it("reads only its own kipimo's rows", () => {
    expect(priceOn(KILO_ROWS, BAG_65000.selling_unit, "2026-12-18")).toEqual(
      BAG_65000,
    );
  });

  it("is none before the first price, never a guess", () => {
    expect(priceOn(KILO_ROWS, PUMBA_KILO.id, "2026-10-31")).toBeUndefined();
    expect(priceOn([], PUMBA_KILO.id, "2026-12-18")).toBeUndefined();
  });

  it("doesn't hang on the order the rows were kept in", () => {
    expect(
      priceOn([...KILO_ROWS].reverse(), PUMBA_KILO.id, "2026-12-18"),
    ).toEqual(KILO_1400);
  });
});
