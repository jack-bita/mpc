// format.stock.test.ts — stock reads as people count it, in each book's order: Swahili puts the word
// first, "mifuko 26 + kilo 35.5"; English the number, "26 mifuko + 35.5 kilo" (02 §15, item 1, Jack,
// 6 Nov 2026). The vipimo's words are the shop's own, from its catalog, so they stay the same in both.
// Here the base unit's words are handed in by hand too ("kilo"); a screen takes them from the open book
// with baseWords (src/offline/stock.ts), so English shows "35.5 kg". Each word has a form for one and
// one for many, picked by the count: "mfuko 1", "mifuko 26" (CAT-2, STK-2).
import { createTranslator } from "use-intl/core";
import { describe, expect, it } from "vitest";

import { type Language, MESSAGES } from "@/i18n/language";

import { Decimal } from "./decimal";
import {
  formatCount,
  formatStock,
  type UnitName,
  type UnitWords,
  type WritePart,
} from "./format";

/** How a screen writes a part, with the open book: t("stock.part", { count, unit }). */
function writerFor(language: Language): WritePart {
  const t = createTranslator({
    locale: language,
    messages: MESSAGES[language],
  });
  return (part) => t("stock.part", part);
}

const units = (...rows: [string, string, string][]): UnitName[] =>
  rows.map(([factor, one, many]) => ({
    factor: new Decimal(factor),
    one,
    many,
  }));

const BAGS = units(["50", "mfuko", "mifuko"]);
const KILO: UnitWords = { one: "kilo", many: "kilo" };
const LITA: UnitWords = { one: "lita", many: "lita" };

/** A stock in Swahili: by default, `quantity` kg of a product sold in bags of 50. */
const swahili = (quantity: string, sizes = BAGS, base = KILO) =>
  formatStock(new Decimal(quantity), sizes, base, writerFor("sw"));

describe("formatStock", () => {
  it("writes E1's stock word first in Swahili, number first in English", () => {
    expect(swahili("1335.5")).toBe("mifuko 26 + kilo 35.5");
    expect(
      formatStock(new Decimal("1335.5"), BAGS, KILO, writerFor("en")),
    ).toBe("26 mifuko + 35.5 kilo");
  });

  it("leaves out a part that is zero", () => {
    expect(swahili("1000")).toBe("mifuko 20");
    expect(swahili("35.5")).toBe("kilo 35.5");
    expect(
      swahili(
        "1335.5",
        units(["50", "mfuko", "mifuko"], ["25", "nusu mfuko", "nusu mifuko"]),
      ),
    ).toBe("mifuko 26 + nusu mfuko 1 + kilo 10.5");
  });

  it("writes each part with its word for one or for many, by its count", () => {
    // Swahili changes the word, not only its ending: mfuko 1, mifuko 2; kipande 1, vipande 3 (CAT-2's note).
    const PIECES: UnitWords = { one: "kipande", many: "vipande" };
    const BOXES = units(["10", "boksi", "maboksi"]);
    expect(swahili("50")).toBe("mfuko 1");
    expect(swahili("100")).toBe("mifuko 2");
    expect(swahili("11", BOXES, PIECES)).toBe("boksi 1 + kipande 1");
    expect(swahili("23", BOXES, PIECES)).toBe("maboksi 2 + vipande 3");
    // A count of 1.5 is many, as 0 is.
    expect(swahili("1.5", [], PIECES)).toBe("vipande 1.5");
    expect(swahili("0", [], PIECES)).toBe("vipande 0");
  });

  it("writes nothing at all as zero of the base unit", () => {
    expect(swahili("0")).toBe("kilo 0");
  });

  it("writes stock with no selling units in the base unit alone", () => {
    expect(swahili("1335.5", [])).toBe("kilo 1,335.5");
  });

  it("writes stock below zero with one minus before the whole", () => {
    // -120 kg counts toward zero: 2 bags and 20 kg, both below zero (ADR-0010).
    expect(swahili("-120")).toBe("-(mifuko 2 + kilo 20)");
    expect(swahili("-20")).toBe("-(kilo 20)");
  });

  it("counts bottles exactly, where floats make 0.3 L into 2 bottles", () => {
    const BOTTLES = units(["0.1", "chupa", "chupa"]);
    expect(swahili("0.3", BOTTLES, LITA)).toBe("chupa 3");
    expect(swahili("2.35", BOTTLES, LITA)).toBe("chupa 23 + lita 0.05");
  });
});

describe("a count of one thing (SALE-17)", () => {
  const BAG: UnitWords = { one: "mfuko", many: "mifuko" };

  it.each([
    ["2.000", "mifuko 2", "2 mifuko"],
    // One takes the word for one; anything else, a half too, the word for many.
    ["1.000", "mfuko 1", "1 mfuko"],
    ["0.500", "mifuko 0.5", "0.5 mifuko"],
  ])("writes %s in each book's order", (quantity, swahili, english) => {
    const count = new Decimal(quantity);
    expect(formatCount(count, BAG, writerFor("sw"))).toBe(swahili);
    expect(formatCount(count, BAG, writerFor("en"))).toBe(english);
  });
});
