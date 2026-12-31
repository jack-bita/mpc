// may-open-drawer.test.ts — who may open the drawer (CASH-1): whoever may count it, on the laptop's own side, or on
// every side. Fake people: the rows are made up.
import { describe, expect, it } from "vitest";

import { DAWA, VYAKULA } from "@/test/devices";
import { staffRow } from "@/test/laptop";

import { mayOpenDrawer } from "./may-open-drawer";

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

describe("who may open Dawa's drawer", () => {
  it("is whoever may count a drawer on Dawa, or on every side", () => {
    const seller = asha([{ side: DAWA.id, permissions: ["drawer.count"] }]);
    expect(mayOpenDrawer(seller, DAWA.id)).toBe(true);
    expect(mayOpenDrawer(asha([], ["drawer.count"]), DAWA.id)).toBe(true);
  });

  it("isn't someone who counts Vyakula's drawer only", () => {
    const vyakula = asha([{ side: VYAKULA.id, permissions: ["drawer.count"] }]);
    expect(mayOpenDrawer(vyakula, DAWA.id)).toBe(false);
  });

  it("isn't someone who sells but may not count", () => {
    const seller = asha([
      { side: DAWA.id, permissions: ["sale.write", "sale.take_payment"] },
    ]);
    expect(mayOpenDrawer(seller, DAWA.id)).toBe(false);
  });
});
