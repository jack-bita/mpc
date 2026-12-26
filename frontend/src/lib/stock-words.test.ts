// stock-words.test.ts — the words a stock is written in, the same on *Uza* and on *Mzigo* (STK-2, STK-10): the shop's
// own word for what it sells, and the base unit's from the open book for the rest. Fake data.
import { createTranslator } from "use-intl/core";
import { describe, expect, it } from "vitest";

import { MESSAGES } from "@/i18n/language";

import { Decimal } from "./decimal";
import { type CountedUnit, stockText } from "./stock-words";

const sw = createTranslator({ locale: "sw", messages: MESSAGES.sw });
const en = createTranslator({ locale: "en", messages: MESSAGES.en });

/** A kipimo: its size in the base unit, and its two words. Counted whole unless a test says it is weighed. */
const kipimo = (
  factor: string,
  word_one: string,
  word_many: string,
  more: Partial<CountedUnit> = {},
): CountedUnit => ({
  factor,
  word_one,
  word_many,
  is_weighed: false,
  is_default: false,
  ...more,
});

const BAG = kipimo("50.000", "mfuko", "mifuko");
const KILO = kipimo("1.000", "kilo", "kilo", { is_weighed: true });

const written = (
  stock: string,
  base_unit: string,
  units: readonly CountedUnit[],
  words = sw,
) => stockText(new Decimal(stock), { base_unit }, units, words);

describe("stockText", () => {
  it("writes E1's stock in the product's vipimo, biggest first, the kilo itself left to the base unit", () => {
    // Pumba's kilo is the base unit sold as it is: counted as a kipimo, 35.5 kg would read "kilo 35 + kilo 0.5".
    expect(written("1335.5", "kg", [KILO, BAG])).toBe("mifuko 26 + kilo 35.5");
    expect(written("50", "kg", [KILO, BAG])).toBe("mfuko 1");
    // In English the kilo's word is the book's, as it is weighed, never the shop's.
    expect(written("35.5", "kg", [KILO, BAG], en)).toBe("35.5 kg");
  });

  it("counts bottles where the shop sells the base unit by the bottle", () => {
    // The vaccine is counted in pieces and sold by the bottle, one piece each: nobody at the shelf says "vipande 20".
    const VACCINE = [kipimo("1.000", "chupa", "chupa")];
    expect(written("20", "pcs", VACCINE)).toBe("chupa 20");
    expect(written("0", "pcs", VACCINE)).toBe("chupa 0");
    expect(written("-2", "pcs", VACCINE)).toBe("-(chupa 2)");
    // The shop's word stays the shop's in English, as a bag's does.
    expect(written("20", "pcs", VACCINE, en)).toBe("20 chupa");
    // A litre bottle: ten of them, not ten litres.
    expect(written("10", "L", [kipimo("1.000", "chupa", "chupa")])).toBe(
      "chupa 10",
    );
  });

  it("counts what is left of a packet in the word it is sold by", () => {
    const TABLETS = [
      kipimo("10.000", "pakiti", "pakiti"),
      kipimo("1.000", "kidonge", "vidonge"),
    ];
    expect(written("314", "pcs", TABLETS)).toBe("pakiti 31 + vidonge 4");
    expect(written("11", "pcs", TABLETS)).toBe("pakiti 1 + kidonge 1");
  });

  it("counts a bottle of one litre before the smaller ones, and what is left after both in litres", () => {
    // Left to the rest's words, the litre bottle never got its turn: ten of them on the shelf read "chupa ndogo 40".
    const BOTTLES = [
      kipimo("0.250", "chupa ndogo", "chupa ndogo"),
      kipimo("1.000", "chupa", "chupa"),
    ];
    expect(written("10", "L", BOTTLES)).toBe("chupa 10");
    expect(written("10.25", "L", BOTTLES)).toBe("chupa 10 + chupa ndogo 1");
    expect(written("0.5", "L", BOTTLES)).toBe("chupa ndogo 2");
    // The litre by the book's word here, never "chupa 0.05": the bottle's own word has just counted whole ones.
    expect(written("10.3", "L", BOTTLES)).toBe(
      "chupa 10 + chupa ndogo 1 + lita 0.05",
    );
    expect(written("-1.25", "L", BOTTLES)).toBe("-(chupa 1 + chupa ndogo 1)");
    // Nothing at all is still said in the shop's word, as with no smaller bottle.
    expect(written("0", "L", BOTTLES)).toBe("chupa 0");
    // And after a bigger size, in its place between the two.
    expect(
      written("45.5", "L", [...BOTTLES, kipimo("20.000", "dumu", "madumu")]),
    ).toBe("madumu 2 + chupa 5 + chupa ndogo 2");
  });

  it("leaves out what is smaller than a kilo sold by weight, as any part of the kilo is sold", () => {
    // A quarter-kilo packet beside the scale: "pakiti 142" for a sack's worth would tell nobody how much is there.
    const PACKET = kipimo("0.250", "pakiti", "pakiti");
    expect(written("35.5", "kg", [KILO, PACKET])).toBe("kilo 35.5");
    expect(written("1335.5", "kg", [PACKET, KILO, BAG])).toBe(
      "mifuko 26 + kilo 35.5",
    );
    // With no kilo sold, the packet is all there is to count in.
    expect(written("35.5", "kg", [PACKET])).toBe("pakiti 142");
  });

  it("takes the counter's first pick when two vipimo are of size 1", () => {
    expect(
      written("3", "pcs", [
        kipimo("1.000", "kipande", "vipande"),
        kipimo("1.000", "chupa", "chupa", { is_default: true }),
      ]),
    ).toBe("chupa 3");
  });

  it("counts two vipimo of one size once, in the word of the counter's first pick", () => {
    // The books let a product have both, as only the names must differ: the same 50 kg as a mfuko and as a gunia. Counted
    // in both, the second would always be 0, and splitIntoUnits refuses it, which took the whole of Mzigo down.
    const SACK = kipimo("50.000", "gunia", "magunia");
    const picked = (unit: CountedUnit) => ({ ...unit, is_default: true });
    expect(written("120", "kg", [picked(BAG), SACK])).toBe(
      "mifuko 2 + kilo 20",
    );
    expect(written("120", "kg", [BAG, picked(SACK)])).toBe(
      "magunia 2 + kilo 20",
    );
    // Neither is the first pick, as when the kilo is: the first in the order given, never both.
    expect(written("120", "kg", [picked(KILO), BAG, SACK])).toBe(
      "mifuko 2 + kilo 20",
    );
  });

  it("gives each base unit one word for one and one for many, in both books, with no kipimo of size 1", () => {
    expect(written("1", "pcs", [])).toBe("kipande 1");
    expect(written("3", "pcs", [])).toBe("vipande 3");
    expect(written("3", "kg", [])).toBe("kilo 3");
    expect(written("3", "L", [])).toBe("lita 3");
    expect(written("3", "m", [])).toBe("mita 3");
    expect(written("1", "pcs", [], en)).toBe("1 piece");
    expect(written("3", "pcs", [], en)).toBe("3 pieces");
    expect(written("3", "kg", [], en)).toBe("3 kg");
    expect(written("1", "L", [], en)).toBe("1 litre");
    expect(written("3", "L", [], en)).toBe("3 litres");
    expect(written("1", "m", [], en)).toBe("1 metre");
    expect(written("3", "m", [], en)).toBe("3 metres");
  });
});
