// sale-keyboard.test.tsx — a whole sale on the Uza screen with the keyboard alone (SALE-3, keyboard first, 03 §14):
// type, ↓ to a size, Enter to add, the quantity, Enter back to the search, the next item, Enter on the empty search
// to the cash. No click anywhere. Fake data: every product, price and amount is made up.
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fillTheLaptop, product, theScreen, tsh, type } from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  vi.useRealTimers();
});

const BAG = "Pumba ya mahindi · Mfuko 50 kg";
const KILO = "Pumba ya mahindi · Kilo";

/** Presses `key` wherever the keyboard is now. */
function press(key: string) {
  const at = document.activeElement;
  if (at === null) throw new Error("nothing has the keyboard");
  fireEvent.keyDown(at, { key });
}
/** Types `text` into whatever box has the keyboard now. */
function typeHere(text: string) {
  const at = document.activeElement;
  if (!(at instanceof HTMLInputElement))
    throw new Error("no box has the keyboard");
  fireEvent.change(at, { target: { value: text } });
}
/** What has the keyboard, by its name as a screen reader says it. */
const focusedName = () =>
  document.activeElement?.getAttribute("aria-label") ??
  document.activeElement?.textContent?.replace(/\s+/g, " ") ??
  "";
const quantity = (name: string) =>
  screen.queryByRole("textbox", {
    name: `Idadi: ${name}`,
  }) as HTMLInputElement | null;
const search = () =>
  screen.getByRole("searchbox", { name: "Tafuta bidhaa" }) as HTMLInputElement;

/** The screen open, the keyboard in its search: the screen moves it there a moment after it shows, and every key
 * here is pressed wherever the keyboard is. */
async function ready() {
  await theScreen();
  await waitFor(() => expect(document.activeElement).toBe(search()));
}

/** Types `text` and waits for Pumba to show under it. */
async function find(text: string) {
  await type(text);
  await product("Pumba ya mahindi");
}

describe("a whole sale by keyboard", () => {
  it("rings up a bag and two kilos, then the cash, with no click", async () => {
    await ready();

    // pum ↓ Enter: the bag, the first size that can be sold.
    await find("pum");
    press("ArrowDown");
    expect(focusedName()).toMatch(/^Mfuko 50 kg/);
    press("Enter");
    await waitFor(() => expect(document.activeElement).toBe(quantity(BAG)));

    // Enter: back to the search, its text chosen, so the next word replaces it.
    press("Enter");
    await waitFor(() => expect(document.activeElement).toBe(search()));
    expect(search().selectionStart).toBe(0);
    expect(search().selectionEnd).toBe(search().value.length);

    // pum ↓ ↓ Enter: the kilo, the second size; 2 Enter.
    await find("pum");
    press("ArrowDown");
    press("ArrowDown");
    expect(focusedName()).toMatch(/^Kilo/);
    press("Enter");
    await waitFor(() => expect(document.activeElement).toBe(quantity(KILO)));
    typeHere("2");
    press("Enter");
    await waitFor(() => expect(document.activeElement).toBe(search()));

    // Done: Esc empties the search, still holding "pum", and Enter on the empty search goes to the cash. Pressed as
    // Asha would, never a box emptied by hand.
    press("Escape");
    press("Enter");
    const cash = screen.getByRole("textbox", { name: "Pesa aliyotoa" });
    await waitFor(() => expect(document.activeElement).toBe(cash));
    typeHere("70000");

    // 65,000 + 2 × 1,400 = 67,800; 70,000 given: 2,200 back.
    expect(
      await screen.findByText(
        (_, element) =>
          element?.getAttribute("role") === "status" &&
          element.textContent?.replace(/\s+/g, " ") ===
            `Chenji: ${tsh("2200")}`,
      ),
    ).toBeDefined();
    // Four searches waiting for the typing to pause: about 2 s alone, more on a busy machine, past the usual 5 s.
  }, 10_000);
});

describe("the keys, one by one", () => {
  it("moves to the first size on Enter too, and adds nothing until a second Enter", async () => {
    await ready();
    await find("pum");

    press("Enter");

    // A moment later: the laptop first asks whether "pum" is a scanned code, as a scan must still win.
    await waitFor(() => expect(focusedName()).toMatch(/^Mfuko 50 kg/));
    // One stray Enter never rings up the wrong size.
    expect(quantity(BAG)).toBeNull();
  });

  it("goes back to the search with ↑ from the first size", async () => {
    await ready();
    await find("pum");
    press("ArrowDown");

    press("ArrowUp");

    expect(document.activeElement).toBe(search());
  });

  it("stays on the last size with ↓, never leaving the list", async () => {
    await ready();
    await find("pum");
    press("ArrowDown");
    press("ArrowDown");

    press("ArrowDown");

    expect(focusedName()).toMatch(/^Kilo/);
  });

  it("passes over what can't be sold: ↓ from the search skips a size with no price", async () => {
    await ready();
    await type("chumvi");
    await product("Chumvi ya mifugo");

    press("ArrowDown");

    // Its one size has no price: nothing to land on, so the keyboard stays in the search.
    expect(document.activeElement).toBe(search());
  });

  it("never lands on the last word's list: ↓ typed quicker than the search waits for the new one", async () => {
    await ready();
    await find("pum");

    // "chumvi" typed and ↓ at once, before the search has settled on it: Pumba's sizes are still on show.
    typeHere("chumvi");
    press("ArrowDown");

    // Never Pumba's bag, which a second Enter would add in place of the salt.
    expect(document.activeElement).toBe(search());
    await product("Chumvi ya mifugo");
    // The salt has no size to sell (no price): the keyboard stays where it was.
    expect(document.activeElement).toBe(search());
  });

  it("goes to the first size once the list answers, for a ↓ pressed before it showed", async () => {
    await ready();

    typeHere("pum");
    press("ArrowDown");

    await waitFor(() => expect(focusedName()).toMatch(/^Mfuko 50 kg/));
  });

  it("forgets a ↓ pressed before the list showed, once more is typed", async () => {
    await ready();

    typeHere("pu");
    press("ArrowDown");
    typeHere("pum");
    await product("Pumba ya mahindi");

    // The typing went on, so the ↓ was for a word left behind: the keyboard stays in the search, for the next letter.
    await act(async () => {});
    expect(document.activeElement).toBe(search());
  });

  it("empties the search with Esc", async () => {
    await ready();
    await find("pum");

    press("Escape");

    expect(search().value).toBe("");
  });

  it("leaves Enter on an empty search alone while the sale has no line", async () => {
    await ready();

    press("Enter");

    expect(document.activeElement).toBe(search());
    expect(screen.queryByRole("textbox", { name: "Pesa aliyotoa" })).toBeNull();
  });
});
