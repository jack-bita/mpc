// sale-phone.test.tsx — the Uza screen on a phone (SALE-3, "working on a phone too"): the *Jumla* and the cash box
// stay held at the bottom of the screen, however long the sale, and every button and box a finger taps is one of the
// design's tall sizes (52 px or 44 px, ADR-0039); the number keys are sale-cash's and sale-lines' tests. jsdom draws no screen, so the test reads the classes that do it.
// Fake data: every product, price and amount is made up.
import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fillTheLaptop, product, theScreen, type } from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  vi.useRealTimers();
});

const BAG = "Pumba ya mahindi · Mfuko 50 kg";

/** A sale of one bag of pumba, with the search still showing Pumba's sizes. */
async function oneBag() {
  await theScreen();
  await type("pum");
  const pumba = await product("Pumba ya mahindi");
  fireEvent.click(within(pumba).getByRole("button", { name: /^Mfuko 50 kg/ }));
  await screen.findByRole("textbox", { name: `Idadi: ${BAG}` });
}

/** The design's two tall sizes: every tap target is one of them. */
const TALL = /h-\(--control-(big|normal)\)/;

describe("the Uza screen on a phone", () => {
  it("holds the Jumla and the cash together at the bottom of the screen", async () => {
    await oneBag();

    const cash = screen.getByRole("textbox", { name: "Pesa aliyotoa" });
    const foot = cash.closest(".sticky");
    expect(foot).not.toBeNull();
    expect(foot?.className).toMatch(/\bbottom-0\b/);
    // Its own white, so the lines scrolling under it never show through.
    expect(foot?.className).toMatch(/\bbg-background\b/);
    expect(within(foot as HTMLElement).getByText("Jumla")).toBeDefined();
  });

  it("gives every button and box a finger's size", async () => {
    await oneBag();

    const taps = [
      ...screen.getAllByRole("button"),
      ...screen.getAllByRole("textbox"),
      screen.getByRole("searchbox", { name: "Tafuta bidhaa" }),
    ];
    // The back arrow, the sizes, the ✕, Futa mauzo yote, the quantity, the cash and the search.
    expect(taps.length).toBeGreaterThanOrEqual(6);
    for (const tap of taps)
      expect(tap.className, tap.getAttribute("aria-label") ?? "").toMatch(TALL);
  });
});
