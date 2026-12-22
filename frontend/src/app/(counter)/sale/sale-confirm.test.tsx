// sale-confirm.test.tsx — *Thibitisha* on the Uza screen (SALE-4): one tap, or Enter in the cash box, keeps the sale
// on the laptop, once, and empties the screen for the next customer under a green line with the receipt's number; a
// save that fails keeps the lines; and each reason that holds the button shows. The document's own numbers are
// confirm.test.ts's. Fake data: every product, price and amount is made up.
import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { counterIsQuiet } from "@/offline/busy";
import { LAST_DEVICE_SEQ } from "@/offline/sync/meta";
import { DAWA } from "@/test/devices";
import { DAWA_DRAWER, PUMBA, PUMBA_STOCK } from "@/test/shop-lists";

import {
  ASHA,
  db,
  fillTheLaptop,
  product,
  theScreen,
  tsh,
  type,
} from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

const BAG = "Pumba ya mahindi · Mfuko 50 kg";
const KILO = "Pumba ya mahindi · Kilo";

const search = () =>
  screen.getByRole("searchbox", { name: "Tafuta bidhaa" }) as HTMLInputElement;
const cash = () =>
  screen.getByRole("textbox", { name: "Pesa aliyotoa" }) as HTMLInputElement;
const quantity = (name: string) =>
  screen.getByRole("textbox", { name: `Idadi: ${name}` });
const button = () => screen.getByRole("button", { name: "Thibitisha" });
const isHeld = () => (button() as HTMLButtonElement).disabled;

/** Adds one of Pumba's sizes to the sale. */
async function add(size: RegExp, name: string) {
  await type("pum");
  const pumba = await product("Pumba ya mahindi");
  fireEvent.click(within(pumba).getByRole("button", { name: size }));
  await screen.findByRole("textbox", { name: `Idadi: ${name}` });
}

/** The card's sale on the screen, a bag and two kilos, 67,800, ready to confirm; `given` in the cash box. */
async function theSale(given = "") {
  await theScreen();
  await add(/^Mfuko 50 kg/, BAG);
  await add(/^Kilo/, KILO);
  fireEvent.change(quantity(KILO), { target: { value: "2" } });
  // Ready with an empty cash box, the exact amount, once the laptop's drawer is read; then the cash.
  await waitFor(() => expect(isHeld()).toBe(false));
  fireEvent.change(cash(), { target: { value: given } });
}

/** Dawa blocks selling past its shelf, as a pull leaves the rule. */
const dawaBlocks = () =>
  act(async () => {
    await db().setting_keys.put({
      key: "stock.block_negative",
      kind: "yes_no",
      scope: "side",
      default: "false",
    });
    await db().setting.put({
      id: "019a5e00-0000-7000-8000-000000000341",
      key: "stock.block_negative",
      side: DAWA.id,
      value: "true",
      effective_from: "2026-12-01",
    });
  });

/** The green line, once it says the sale was kept; its spaces plain. */
const keptLine = async () => {
  const words = await screen.findByText(/^Mauzo yamehifadhiwa/);
  return words.closest('[role="status"]')?.textContent?.replace(/\s+/g, " ");
};
const documents = () => db().documents.toArray();

describe("Thibitisha", () => {
  it("keeps the sale at one tap, and shows its receipt, its total and the change", async () => {
    await theSale("70,000");

    fireEvent.click(button());

    const line = await keptLine();
    expect(line).toContain("Mauzo yamehifadhiwa · Risiti D1-0012");
    expect(line).toContain(`Jumla: ${tsh("67800")} · Chenji: ${tsh("2200")}`);
    const [sale, ...others] = await documents();
    expect(others).toEqual([]);
    expect(sale).toMatchObject({
      type: "sale",
      created_by: ASHA.id,
      payload: {
        number: "D1-0012",
        total: "67800.00",
        cash: { account: DAWA_DRAWER.id, amount: "67800.00" },
      },
    });
    // Waiting for the internet, and its goods off the shelf already.
    expect(await db().outbox.toArray()).toMatchObject([
      { id: sale?.id, device_seq: 58, status: "waiting" },
    ]);
    expect(
      (await db().pending_effects.toArray()).map((row) => row.quantity).sort(),
    ).toEqual(["-2.000", "-50.000"]);
  });

  it("keeps it at Enter in the cash box too, and an empty box is the exact amount", async () => {
    await theSale();

    fireEvent.keyDown(cash(), { key: "Enter" });

    const line = await keptLine();
    expect(line).toContain(`Jumla: ${tsh("67800")}`);
    expect(line).not.toContain("Chenji");
    expect(await documents()).toHaveLength(1);
  });

  it("keeps one sale at two quick taps, or a tap and an Enter", async () => {
    await theSale("70000");

    fireEvent.click(button());
    fireEvent.keyDown(cash(), { key: "Enter" });
    fireEvent.click(button());

    await keptLine();
    // A second save, had one begun, would land by the time this one more read is done.
    await act(() => db().outbox.count());
    expect(await documents()).toHaveLength(1);
  });

  it("holds the lines still while it saves: what is kept is what the screen showed", async () => {
    await theSale("70000");

    fireEvent.click(button());
    // Before the save is done: a number typed, and a line taken off, change nothing.
    fireEvent.change(quantity(KILO), { target: { value: "9" } });
    expect((quantity(KILO) as HTMLInputElement).value).toBe("2");
    fireEvent.click(screen.getByRole("button", { name: `Ondoa ${BAG}` }));
    expect(quantity(BAG)).toBeDefined();

    expect(await keptLine()).toContain(`Jumla: ${tsh("67800")}`);
    expect(await documents()).toMatchObject([
      { payload: { total: "67800.00" } },
    ]);
  });

  it("isn't pressed by an Enter held down on the way from the search", async () => {
    // Enter in the empty search brings the keyboard to the cash; the same key still down repeats there.
    await theSale();

    fireEvent.keyDown(cash(), { key: "Enter", repeat: true });

    await act(() => db().outbox.count());
    expect(await documents()).toEqual([]);
    expect(quantity(BAG)).toBeDefined();
  });

  it("isn't pressed by the second of two quick Enters in the empty search; a moment later it is", async () => {
    await theSale();
    fireEvent.change(search(), { target: { value: "" } });

    fireEvent.keyDown(search(), { key: "Enter" });
    expect(document.activeElement).toBe(cash());
    fireEvent.keyDown(cash(), { key: "Enter" });

    await act(() => db().outbox.count());
    expect(await documents()).toEqual([]);

    // She has looked at the Jumla, and presses again: the exact amount.
    await new Promise((done) => setTimeout(done, 550));
    fireEvent.keyDown(cash(), { key: "Enter" });
    await keptLine();
    expect(await documents()).toHaveLength(1);
  });

  it("is pressed at once by an Enter after an amount, however quick", async () => {
    await theSale("70000");

    act(() => cash().focus());
    fireEvent.keyDown(cash(), { key: "Enter" });

    await keptLine();
  });

  it("leaves an empty sale for the next customer, the keyboard in an empty search", async () => {
    await theSale("70000");

    fireEvent.click(button());
    await keptLine();

    await screen.findByText("Bado hakuna bidhaa kwenye mauzo haya.");
    expect(screen.queryByRole("textbox", { name: "Pesa aliyotoa" })).toBeNull();
    expect(search().value).toBe("");
    expect(document.activeElement).toBe(search());
  });

  it("keeps the green line until the next product is added, whose cash box starts blank", async () => {
    await theSale("70000");
    fireEvent.click(button());
    await keptLine();

    // Searching alone leaves it: Asha may still be counting out the change.
    await type("pum");
    const pumba = await product("Pumba ya mahindi");
    expect(screen.queryByText(/^Mauzo yamehifadhiwa/)).not.toBeNull();
    // The bag and the two kilos are off the shelf already: 1,335.5 − 52 kg.
    expect(
      await within(pumba).findByText("Mzigo: mifuko 25 + kilo 33.5"),
    ).toBeDefined();

    fireEvent.click(within(pumba).getByRole("button", { name: /^Kilo/ }));
    await screen.findByRole("textbox", { name: `Idadi: ${KILO}` });
    expect(screen.queryByText(/^Mauzo yamehifadhiwa/)).toBeNull();
    expect(cash().value).toBe("");
  });

  it("keeps the counter busy while the green line shows, so no update takes the change away", async () => {
    await theSale("70000");
    fireEvent.click(button());
    await keptLine();

    await screen.findByText("Bado hakuna bidhaa kwenye mauzo haya.");
    // Long enough for a busy counter that let go to have done so.
    await new Promise((done) => setTimeout(done, 50));
    expect(await counterIsQuiet()).toBe(false);

    // She leaves the screen: quiet, so a waiting update may come.
    cleanup();
    await waitFor(async () => expect(await counterIsQuiet()).toBe(true));
  });

  it("gives the next sale the next number", async () => {
    await theSale();
    fireEvent.click(button());
    await keptLine();

    await add(/^Kilo/, KILO);
    await waitFor(() => expect(isHeld()).toBe(false));
    fireEvent.click(button());

    expect(await keptLine()).toContain("Risiti D1-0013");
  });
});

describe("a save that fails", () => {
  it("says so, keeps the lines and the cash, and the next tap saves", async () => {
    await theSale("70000");
    const refused = vi
      .spyOn(db().documents, "add")
      .mockRejectedValueOnce(new Error("the disk is full"));
    vi.spyOn(console, "error").mockImplementation(() => undefined);

    fireEvent.click(button());

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Mauzo hayakuhifadhiwa",
    );
    expect(quantity(BAG)).toBeDefined();
    expect(cash().value).toBe("70000");
    expect(await documents()).toEqual([]);

    refused.mockRestore();
    fireEvent.click(button());
    // The failed save took no number: the first one kept is still 0012.
    expect(await keptLine()).toContain("Risiti D1-0012");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("asks for a moment on a laptop still filling for the first time", async () => {
    await theSale();
    await act(() => db().meta.delete(LAST_DEVICE_SEQ));

    fireEvent.click(button());

    expect((await screen.findByRole("alert")).textContent).toMatch(
      /^Subiri kidogo/,
    );
    expect(quantity(BAG)).toBeDefined();
  });
});

describe("a sale the server refused", () => {
  it("is named on the screen, by its receipt, and the next customer is served all the same", async () => {
    await theSale();
    fireEvent.click(button());
    await keptLine();
    expect(screen.queryByRole("alert")).toBeNull();

    // The push's answer, as it sets a record aside (push.ts).
    const [row] = await db().outbox.toArray();
    await act(() =>
      db().outbox.update(row?.id ?? "", {
        status: "needs_attention",
        last_error: "document.maker_unknown",
      }),
    );

    const warning = await screen.findByRole("alert", {
      name: "Kumbukumbu zilizokataliwa na seva",
    });
    expect(warning.textContent).toContain("risiti D1-0012");
    // Under the sale, so the search stays where the seller's eyes expect it.
    expect(
      search().compareDocumentPosition(warning) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    await add(/^Kilo/, KILO);
    await waitFor(() => expect(isHeld()).toBe(false));
  });
});

describe("what holds it", () => {
  it("is held while a quantity is no number, and says to check it", async () => {
    await theSale();

    fireEvent.change(quantity(KILO), { target: { value: "" } });

    expect(isHeld()).toBe(true);
    expect(screen.getByText(/^Jumla haijakamilika/)).toBeDefined();
    // Enter in the cash box is the same tap, so it is held too.
    fireEvent.keyDown(cash(), { key: "Enter" });
    await act(() => db().outbox.count());
    expect(await documents()).toEqual([]);
  });

  it("is held while the cash is short, or no number: the words beside the box say it", async () => {
    await theSale("66600");
    expect(isHeld()).toBe(true);
    expect(screen.getByText(/^Bado:/)).toBeDefined();

    fireEvent.change(cash(), { target: { value: "elfu" } });
    expect(isHeld()).toBe(true);
    expect(
      screen.getByText("Andika kiasi kwa shilingi nzima, bila senti."),
    ).toBeDefined();
  });

  it("is held when a product is scanned into the cash box, and the sale stays", async () => {
    await theSale();

    // The scanner types where the keyboard is, and presses its own Enter.
    fireEvent.change(cash(), { target: { value: "62012345" } });
    fireEvent.keyDown(cash(), { key: "Enter" });

    expect(isHeld()).toBe(true);
    expect(screen.getByText(/^Kiasi hiki ni kikubwa mno/)).toBeDefined();
    await act(() => db().outbox.count());
    expect(await documents()).toEqual([]);
    expect(quantity(BAG)).toBeDefined();
  });

  it("is held for a medicine with lots, by its name (until SALE-8)", async () => {
    await db().product.put({ ...PUMBA, tracks_batches: true });
    await theScreen();
    await add(/^Kilo/, KILO);

    expect(await screen.findByText(/namba ya batch/)).toBeDefined();
    expect(isHeld()).toBe(true);
  });

  it("is held for a product the office switched to lots while it was on the sale", async () => {
    await theSale();
    expect(isHeld()).toBe(false);

    // A pull brings the switch: the line's own copy of the product is older.
    await act(() => db().product.put({ ...PUMBA, tracks_batches: true }));

    expect(await screen.findByText(/namba ya batch/)).toBeDefined();
    expect(isHeld()).toBe(true);
  });

  it("is held for more than the shelf holds, only where the side blocks it", async () => {
    await db().stock_balance.put({ ...PUMBA_STOCK, quantity: "10.000" });
    await theSale();
    // A warning alone: the bag in the customer's hands is sold (ADR-0010).
    expect(isHeld()).toBe(false);

    await dawaBlocks();

    await waitFor(() => expect(isHeld()).toBe(true));
    expect(
      screen.getByText(/^Pumba ya mahindi: idadi imezidi mzigo/),
    ).toBeDefined();
  });

  it("is held for a product a pull archived mid-sale, where the side blocks", async () => {
    await theSale();
    await dawaBlocks();
    expect(isHeld()).toBe(false);

    await act(() => db().product.delete(PUMBA.id));

    expect(
      await screen.findByText(
        "Pumba ya mahindi haiuzwi tena. Iondoe ili uendelee.",
      ),
    ).toBeDefined();
    expect(isHeld()).toBe(true);
  });

  it("is held where the laptop knows no drawer for this side", async () => {
    await db().payment_account.clear();
    await theScreen();
    await add(/^Kilo/, KILO);

    expect(await screen.findByText(/hauna droo ya pesa/)).toBeDefined();
    expect(isHeld()).toBe(true);
  });
});
