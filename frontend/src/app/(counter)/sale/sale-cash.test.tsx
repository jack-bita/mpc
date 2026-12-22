// sale-cash.test.tsx — *Pesa aliyotoa* on the Uza screen (SALE-3): the change for cash above the Jumla, what is still
// owed below it, what isn't an amount, the phone's number keys, and a sale cleared taking its cash with it. Fake
// data: every product, price and amount is made up.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fillTheLaptop, product, theScreen, tsh, type } from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  vi.useRealTimers();
});

const BAG = "Pumba ya mahindi · Mfuko 50 kg";
const cash = () =>
  screen.queryByRole("textbox", {
    name: "Pesa aliyotoa",
  }) as HTMLInputElement | null;

/** A sale of one bag of pumba, at 65,000. */
async function oneBag() {
  await theScreen();
  await type("pum");
  const pumba = await product("Pumba ya mahindi");
  fireEvent.click(within(pumba).getByRole("button", { name: /^Mfuko 50 kg/ }));
  await screen.findByRole("textbox", { name: `Idadi: ${BAG}` });
}

/** The words under the cash box. */
const backWords = async (text: string) =>
  screen.findByText(
    (_, element) =>
      element?.tagName === "P" &&
      element.getAttribute("role") === "status" &&
      element.textContent?.replace(/\s+/g, " ") === text,
  );

describe("the cash given", () => {
  it("isn't asked before the sale has a line", async () => {
    await theScreen();
    expect(cash()).toBeNull();
  });

  it("shows the change: 70,000 for a bag of 65,000 is 5,000", async () => {
    await oneBag();
    fireEvent.change(cash() as HTMLInputElement, {
      target: { value: "70,000" },
    });

    expect(await backWords(`Chenji: ${tsh("5000")}`)).toBeDefined();
  });

  it("shows what is still owed: 60,000 for 65,000 leaves 5,000", async () => {
    await oneBag();
    fireEvent.change(cash() as HTMLInputElement, {
      target: { value: "60000" },
    });

    expect(await backWords(`Bado: ${tsh("5000")}`)).toBeDefined();
  });

  it("says what an amount must be, and works nothing out from one that isn't", async () => {
    await oneBag();
    fireEvent.change(cash() as HTMLInputElement, {
      target: { value: "70000.50" },
    });

    expect(
      await screen.findByText("Andika kiasi kwa shilingi nzima, bila senti."),
    ).toBeDefined();
    expect(cash()?.getAttribute("aria-invalid")).toBe("true");
    expect(screen.queryByText(/^Chenji|^Bado/)).toBeNull();
  });

  it("opens the phone's number keys", async () => {
    await oneBag();
    expect(cash()?.getAttribute("inputmode")).toBe("numeric");
  });

  it("goes with the sale: the next customer's starts blank", async () => {
    await oneBag();
    fireEvent.change(cash() as HTMLInputElement, {
      target: { value: "70000" },
    });
    fireEvent.click(screen.getByRole("button", { name: `Ondoa ${BAG}` }));
    await waitFor(() => expect(cash()).toBeNull());

    await type("pumb");
    const pumba = await product("Pumba ya mahindi");
    fireEvent.click(within(pumba).getByRole("button", { name: /^Kilo/ }));

    await waitFor(() => expect(cash()?.value).toBe(""));
  });
});
