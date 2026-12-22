// sale-lines.test.tsx — *Mauzo haya* on the Uza screen (SALE-3): a kipimo picked becomes a line, the same one again
// adds 1, a scan adds at once, a quantity typed changes the line's total and the *Jumla*, ✕ and *Futa mauzo yote* take
// lines off, a price pulled mid-sale leaves a line at its price, and the counter is busy while the sale has lines.
// Fake data: every product, price and number is made up.
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { counterIsQuiet } from "@/offline/busy";
import { KILO_1400, PUMBA, PUMBA_KILO } from "@/test/shop-lists";

import {
  CHUMVI_KILO,
  db,
  fillTheLaptop,
  MASHUDU_KILO,
  product,
  roundingStep,
  theScreen,
  tsh,
  type,
} from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  vi.useRealTimers();
});

/** The sale's lines on show. */
const lines = () =>
  within(screen.getByRole("region", { name: "Mauzo haya" })).getAllByRole(
    "listitem",
  );
/** The line named "product · size". */
const line = (name: string) =>
  within(screen.getByRole("region", { name: "Mauzo haya" })).getByRole(
    "listitem",
    { name },
  );
/** The quantity box of the line named "product · size". */
const quantity = (name: string) =>
  screen.getByRole("textbox", { name: `Idadi: ${name}` }) as HTMLInputElement;
/** The *Jumla*'s amount, as the page writes it. */
const jumla = () =>
  screen
    .getByText("Jumla")
    .parentElement?.textContent?.replace("Jumla", "")
    .replace(/\s+/g, " ") ?? "";

/** What a quantity must be, under its box. */
const QUANTITY_WRONG = "Andika idadi kamili, kuanzia 1 hadi 99,999.";

const BAG = "Pumba ya mahindi · Mfuko 50 kg";
const KILO = "Pumba ya mahindi · Kilo";

/** Searches "pum" and taps the kipimo named `size` (the button's words start with it). */
async function pick(size: "Mfuko 50 kg" | "Kilo") {
  await type("pum");
  const pumba = await product("Pumba ya mahindi");
  fireEvent.click(
    within(pumba).getByRole("button", { name: new RegExp(`^${size}`) }),
  );
}

describe("adding a line", () => {
  it("makes a kipimo picked a line of 1, at its price, and moves the keyboard to its quantity", async () => {
    await theScreen();
    expect(
      screen.getByText("Bado hakuna bidhaa kwenye mauzo haya."),
    ).toBeDefined();

    await pick("Mfuko 50 kg");

    const bag = await waitFor(() => line(BAG));
    expect(quantity(BAG).value).toBe("1");
    expect(within(bag).getByText(`× ${tsh("65000")}`)).toBeDefined();
    await waitFor(() => expect(document.activeElement).toBe(quantity(BAG)));
    await waitFor(() => expect(jumla()).toBe(tsh("65000")));
  });

  it("adds 1 to the line when the same kipimo is picked again", async () => {
    await theScreen();
    await pick("Mfuko 50 kg");
    await pick("Mfuko 50 kg");

    await waitFor(() => expect(quantity(BAG).value).toBe("2"));
    expect(lines()).toHaveLength(1);
    await waitFor(() => expect(jumla()).toBe(tsh("130000")));
  });

  it("adds a kipimo at once when its code is scanned, and empties the box for the next", async () => {
    const box = await theScreen();
    await type("6201234500012");
    fireEvent.keyDown(box, { key: "Enter" });

    await waitFor(() => expect(quantity(BAG).value).toBe("1"));
    expect((box as HTMLInputElement).value).toBe("");
  });

  it("keeps the keyboard in the search after a scan, so a second scan of the bag makes 2", async () => {
    const box = await theScreen();
    // The screen moves the keyboard to its search a moment after it shows: a slow machine scanned before that.
    await waitFor(() => expect(document.activeElement).toBe(box));
    // A scanner is a quick keyboard: it types wherever the keyboard is, then presses Enter there. So each scan goes
    // to whatever has the keyboard, never to the search box by name.
    const scanHere = async (code: string) => {
      const at = document.activeElement as HTMLInputElement;
      fireEvent.change(at, { target: { value: code } });
      await waitFor(() => expect(at.value).toBe(code));
      fireEvent.keyDown(at, { key: "Enter" });
    };

    await scanHere("6201234500012");
    await waitFor(() => expect(quantity(BAG).value).toBe("1"));
    // The screen moves the keyboard after the line is drawn: let React finish before looking where it is.
    await act(async () => {});
    expect(document.activeElement).toBe(
      screen.getByRole("searchbox", { name: "Tafuta bidhaa" }),
    );

    await scanHere("6201234500012");
    // Never 62012 bags: the code went to the search, not into the quantity box.
    await waitFor(() => expect(quantity(BAG).value).toBe("2"));
    expect(lines()).toHaveLength(1);
  });

  it("adds a code once for two quick Enters: a scanner that sends two, or a seller who presses twice", async () => {
    const box = await theScreen();
    await type("6201234500012");

    // Both before the first has read the code: one scan, one bag.
    fireEvent.keyDown(box, { key: "Enter" });
    fireEvent.keyDown(box, { key: "Enter" });

    await waitFor(() => expect(quantity(BAG).value).toBe("1"));
    // Every read settled: still one bag.
    await act(async () => {});
    await new Promise((done) => setTimeout(done, 100));
    expect(quantity(BAG).value).toBe("1");
  });

  it("offers no button for what can't be sold here: another side's product, or no price", async () => {
    await theScreen();
    await type("mashudu");
    const mashudu = await product("Mashudu ya alizeti");
    expect(within(mashudu).queryByRole("button")).toBeNull();

    await type("chumvi");
    const chumvi = await product("Chumvi ya mifugo");
    expect(within(chumvi).queryByRole("button")).toBeNull();
  });
});

describe("a scan that adds nothing", () => {
  /** Scans `code` into the search: its digits, then the scanner's Enter. */
  async function scan(code: string) {
    const box = await theScreen();
    await type(code);
    fireEvent.keyDown(box, { key: "Enter" });
    return box as HTMLInputElement;
  }
  /** Every read after the scan settled; then no line was made, and the code stays in the box, the list under it. */
  async function nothingAdded(box: HTMLInputElement, code: string) {
    await act(async () => {});
    await new Promise((done) => setTimeout(done, 100));
    expect(screen.queryByRole("region", { name: "Mauzo haya" })).toBeNull();
    expect(box.value).toBe(code);
  }

  it("of another side's kipimo: Mashudu's kilo at the Dawa laptop", async () => {
    await db().selling_unit.put({ ...MASHUDU_KILO, barcode: "6205555000003" });
    const box = await scan("6205555000003");

    await product("Mashudu ya alizeti");
    await nothingAdded(box, "6205555000003");
  });

  it("of a kipimo with no price: the salt's kilo", async () => {
    await db().selling_unit.put({ ...CHUMVI_KILO, barcode: "6206666000004" });
    const box = await scan("6206666000004");

    await product("Chumvi ya mifugo");
    await nothingAdded(box, "6206666000004");
  });

  it("of a product's own code, which names no size: the seller picks it", async () => {
    await db().product.put({ ...PUMBA, barcodes: ["6207777000005"] });
    const box = await scan("6207777000005");

    await product("Pumba ya mahindi");
    await nothingAdded(box, "6207777000005");
  });

  it("of a code two sizes share: the seller picks which", async () => {
    // The kilo's sack printed with the bag's code.
    await db().selling_unit.put({ ...PUMBA_KILO, barcode: "6201234500012" });
    const box = await scan("6201234500012");

    await product("Pumba ya mahindi");
    await nothingAdded(box, "6201234500012");
  });
});

describe("the sums", () => {
  it("rings up the story's bag and two kilos to 67,800", async () => {
    await theScreen();
    await pick("Mfuko 50 kg");
    await pick("Kilo");
    await waitFor(() => quantity(KILO));

    fireEvent.change(quantity(KILO), { target: { value: "2" } });

    await waitFor(() => expect(jumla()).toBe(tsh("67800")));
    expect(within(line(KILO)).getByText(tsh("2800"))).toBeDefined();
  });

  it("rounds each line to the shop's step: with a step of 50, 3 × 1,310 is 3,950", async () => {
    await roundingStep("50.00");
    await db().price.put({ ...KILO_1400, retail: "1310.00" });
    await theScreen();
    await pick("Kilo");
    await waitFor(() => quantity(KILO));

    fireEvent.change(quantity(KILO), { target: { value: "3" } });

    await waitFor(() => expect(jumla()).toBe(tsh("3950")));
  });

  it("keeps working with a damaged rounding step: the line is there, its sums blank", async () => {
    await roundingStep("abc");
    await theScreen();
    await pick("Kilo");

    expect(
      await screen.findByRole("textbox", { name: `Idadi: ${KILO}` }),
    ).toBeDefined();
    expect(jumla()).toBe("");
  });

  it("says what a quantity must be once the box is left, and shows no Jumla while it isn't one", async () => {
    await theScreen();
    await pick("Kilo");
    await waitFor(() => quantity(KILO));

    fireEvent.change(quantity(KILO), { target: { value: "0" } });
    fireEvent.blur(quantity(KILO));

    expect(await screen.findByText(QUANTITY_WRONG)).toBeDefined();
    expect(quantity(KILO).getAttribute("aria-invalid")).toBe("true");
    expect(jumla()).toBe("");
  });

  it("stays quiet while the quantity is typed: an emptied box is no mistake yet", async () => {
    await theScreen();
    await pick("Kilo");
    await waitFor(() => quantity(KILO));

    // Asha empties the box to write 3 over the 1.
    fireEvent.change(quantity(KILO), { target: { value: "" } });

    await act(async () => {});
    expect(screen.queryByText(QUANTITY_WRONG)).toBeNull();
    expect(quantity(KILO).getAttribute("aria-invalid")).toBeNull();
    // Still no Jumla: a total that left the line out would be wrong.
    expect(jumla()).toBe("");
  });

  it("keeps the keyboard in an empty quantity at Enter, and says what it must be", async () => {
    await theScreen();
    await pick("Kilo");
    await waitFor(() => expect(document.activeElement).toBe(quantity(KILO)));

    fireEvent.change(quantity(KILO), { target: { value: "" } });
    fireEvent.keyDown(quantity(KILO), { key: "Enter" });

    expect(await screen.findByText(QUANTITY_WRONG)).toBeDefined();
    expect(document.activeElement).toBe(quantity(KILO));
  });

  it("keeps a line at the price it was added at when a pull brings a new one; the next takes the new", async () => {
    await theScreen();
    await pick("Kilo");
    await waitFor(() => quantity(KILO));

    // Meneja fixes today's kilo to 1,500, and the laptop's next pull brings it while the sale is open.
    await act(() =>
      db().price.put({
        ...KILO_1400,
        id: "019a5e00-0000-7000-8000-000000000304",
        retail: "1500.00",
        effective_from: "2026-12-21",
      }),
    );
    const pumba = await product("Pumba ya mahindi");
    await within(pumba).findByText(tsh("1500"));
    fireEvent.click(within(pumba).getByRole("button", { name: /^Kilo/ }));

    await waitFor(() => expect(lines()).toHaveLength(2));
    expect(
      lines().map((one) =>
        within(one).getByText(/^×/).textContent?.replace(/\s+/g, " "),
      ),
    ).toEqual([`× ${tsh("1400")}`, `× ${tsh("1500")}`]);
  });
});

describe("taking lines off", () => {
  it("takes a line off with its ✕, and gives the keyboard back to the search", async () => {
    const box = await theScreen();
    await pick("Mfuko 50 kg");
    await pick("Kilo");
    await waitFor(() => quantity(KILO));

    fireEvent.click(screen.getByRole("button", { name: `Ondoa ${BAG}` }));

    expect(lines()).toHaveLength(1);
    expect(document.activeElement).toBe(box);
  });

  it("empties the sale only once Futa is pressed in the sheet; Ghairi keeps it", async () => {
    await theScreen();
    await pick("Mfuko 50 kg");
    await waitFor(() => quantity(BAG));

    fireEvent.click(screen.getByRole("button", { name: "Futa mauzo yote" }));
    // The sheet's code loads at the first tap (clear-sheet.tsx): in a busy test run, compiling it takes a moment.
    const sheet = await screen.findByRole(
      "dialog",
      { name: "Futa mauzo yote?" },
      { timeout: 3000 },
    );
    expect(
      within(sheet).getByText("Bidhaa 1 itaondolewa kwenye mauzo haya."),
    ).toBeDefined();
    fireEvent.click(within(sheet).getByRole("button", { name: "Ghairi" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(lines()).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: "Futa mauzo yote" }));
    fireEvent.click(
      within(
        await screen.findByRole("dialog", {}, { timeout: 3000 }),
      ).getByRole("button", {
        name: "Futa",
      }),
    );

    expect(
      await screen.findByText("Bado hakuna bidhaa kwenye mauzo haya."),
    ).toBeDefined();
  });
});

describe("the busy counter (SYNC-13)", () => {
  it("is busy while the sale has lines, so no update reloads it, and quiet once it is empty", async () => {
    await theScreen();
    expect(await counterIsQuiet()).toBe(true);

    await pick("Mfuko 50 kg");
    await waitFor(async () => expect(await counterIsQuiet()).toBe(false));

    fireEvent.click(screen.getByRole("button", { name: `Ondoa ${BAG}` }));
    await waitFor(async () => expect(await counterIsQuiet()).toBe(true));
  });
});
