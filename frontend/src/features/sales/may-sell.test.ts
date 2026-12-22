// may-sell.test.ts — who may open the sale screen (SALE-3): both selling keys, on the laptop's own side, or on
// every side. Fake people: the rows are made up.
import { describe, expect, it } from "vitest";

import { DAWA, VYAKULA } from "@/test/devices";
import { staffRow } from "@/test/laptop";

import { maySell, SELLING_KEYS } from "./may-sell";

/** Asha's row on the laptop, holding `onSides` on each side named and `everySide` on all. */
function asha(
  onSides: { side: string; permissions: string[] }[],
  everySide: string[] = [],
) {
  return {
    ...staffRow("019a5e00-0000-7000-8000-0000000000c2", "Asha Mfano", "Asha"),
    permissions: { every_side: everySide, sides: onSides },
  };
}

describe("who may sell at the Dawa laptop", () => {
  it("is a seller with both keys on Dawa", () => {
    const seller = asha([{ side: DAWA.id, permissions: [...SELLING_KEYS] }]);
    expect(maySell(seller, DAWA.id)).toBe(true);
  });

  it("isn't someone who may write a sale but not take its money", () => {
    // A Foods order writer (spec §6): the server would flag a sale she pushed (SALE-15).
    const writer = asha([{ side: DAWA.id, permissions: ["sale.write"] }]);
    expect(maySell(writer, DAWA.id)).toBe(false);
  });

  it("isn't a seller whose keys are on Vyakula only", () => {
    // Her sale here would take Dawa's stock and go into Dawa's drawer.
    const vyakula = asha([
      { side: VYAKULA.id, permissions: [...SELLING_KEYS] },
    ]);
    expect(maySell(vyakula, DAWA.id)).toBe(false);
  });

  it("is someone holding the keys on every side, or one there and one here", () => {
    expect(maySell(asha([], [...SELLING_KEYS]), DAWA.id)).toBe(true);
    const mixed = asha(
      [{ side: DAWA.id, permissions: ["sale.take_payment"] }],
      ["sale.write"],
    );
    expect(maySell(mixed, DAWA.id)).toBe(true);
  });

  it("isn't a loader with no keys", () => {
    expect(maySell(asha([]), DAWA.id)).toBe(false);
  });
});
