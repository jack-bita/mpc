// sale-find.test.tsx — the Uza screen's search (SALE-3): what a typed text or a scanned code finds, each product with
// its stock on this laptop's side and each kipimo at today's price; a close answer said as close; another side's
// product, and a kipimo with no price, shown for what they are. Fake data: every product, price and number is made up.
import { act, screen, waitFor, within } from "@testing-library/react";
import Dexie from "dexie";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readSoldOften } from "@/offline/often";
import { saveDocument } from "@/offline/outbox";
import { SALE } from "@/offline/receipts";
import { PUMBA, PUMBA_ON_DAWA, PUMBA_STOCK } from "@/test/shop-lists";

import {
  ASHA,
  CHUMVI_KILO,
  db,
  fillTheLaptop,
  MASHUDU_ON_VYAKULA,
  product,
  theScreen,
  tsh,
  type,
  VYAKULA_SIDE,
} from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  vi.useRealTimers();
});

describe("the box", () => {
  it("is ready to type as the screen opens", async () => {
    const box = await theScreen();
    await waitFor(() => expect(document.activeElement).toBe(box));
  });
});

describe("what a search finds", () => {
  it("shows Pumba with its stock on this side and each kipimo at today's price, the bag first", async () => {
    await theScreen();
    await type("pum");

    const pumba = await product("Pumba ya mahindi");
    expect(
      within(pumba).getByText("Mzigo: mifuko 26 + kilo 35.5"),
    ).toBeDefined();
    const sizes = within(pumba)
      .getAllByRole("listitem")
      .map((size) => size.textContent?.replace(/\s+/g, " "));
    // Today's kilo is 1,400: tomorrow's 1,450 is on the laptop, and waits for the shop's midnight.
    expect(sizes).toEqual([`Mfuko 50 kg${tsh("65000")}`, `Kilo${tsh("1400")}`]);
  });

  it("says its stock in bottles when the shop sells it by the bottle", async () => {
    // Pumba's stock on Dawa, of a vaccine counted in pieces and sold by the bottle, one piece each (STK-10).
    const VACCINE = "019a5e00-0000-7000-8000-000000000361";
    await db().product.put({
      ...PUMBA,
      id: VACCINE,
      name: "Chanjo ya kideri",
      base_unit: "pcs",
    });
    await db().product_side.put({
      ...PUMBA_ON_DAWA,
      id: "019a5e00-0000-7000-8000-000000000362",
      product: VACCINE,
    });
    await db().selling_unit.put({
      ...CHUMVI_KILO,
      id: "019a5e00-0000-7000-8000-000000000363",
      product: VACCINE,
      name: "Chupa ya dozi 100",
      word_one: "chupa",
      word_many: "chupa",
      is_weighed: false,
    });
    await db().stock_balance.put({
      ...PUMBA_STOCK,
      id: "019a5e00-0000-7000-8000-000000000364",
      product: VACCINE,
      quantity: "20.000",
    });
    await theScreen();
    await type("kideri");

    const vaccine = await product("Chanjo ya kideri");
    expect(within(vaccine).getByText("Mzigo: chupa 20")).toBeDefined();
  });

  it("says a close answer is close", async () => {
    await theScreen();
    await type("pmba");

    await product("Pumba ya mahindi");
    expect(
      screen.getByText("Hakuna inayolingana na “pmba”. Zinazokaribia:"),
    ).toBeDefined();
  });

  it("says when nothing is found", async () => {
    await theScreen();
    await type("trekta");

    expect(
      await screen.findByText(
        "Hakuna bidhaa inayolingana na “trekta”.",
        undefined,
        { timeout: 3000 },
      ),
    ).toBeDefined();
  });

  it("finds the product a scanned code is printed on", async () => {
    await theScreen();
    await type("6201234500012");

    expect(await product("Pumba ya mahindi")).toBeDefined();
  });
});

describe("what this laptop sells often", () => {
  // Wheat bran, beside Pumba ya mahindi: "pum" starts a word of both.
  const WHEAT = {
    ...PUMBA,
    id: "019a5e00-0000-7000-8000-000000000341",
    name: "Pumba ya ngano",
  };
  /** Sells wheat bran `times` times on this laptop. */
  async function sellsWheat(times: number) {
    for (let n = 0; n < times; n += 1)
      await saveDocument(db(), {
        type: SALE,
        schema_version: 1,
        created_by: ASHA.id,
        payload: { lines: [{ product: WHEAT.id }] },
      });
  }
  /** The found products' names, from the top. */
  const names = () =>
    within(screen.getByRole("list", { name: "Bidhaa zilizopatikana" }))
      .getAllByRole("listitem")
      .map((item) => item.getAttribute("aria-label"))
      .filter((name) => name?.startsWith("Pumba"));

  beforeEach(async () => {
    await db().product.put(WHEAT);
    await db().product_side.put({
      ...PUMBA_ON_DAWA,
      id: "019a5e00-0000-7000-8000-000000000342",
      product: WHEAT.id,
    });
  });

  it("comes first, for the same words", async () => {
    await sellsWheat(12);
    await theScreen();
    await type("pum");

    await product(WHEAT.name);
    expect(names()).toEqual([WHEAT.name, PUMBA.name]);
  });

  it("counts a sale made since the screen opened, at the next search", async () => {
    await theScreen();
    await type("pum");
    await product(WHEAT.name);
    expect(names()).toEqual([PUMBA.name, WHEAT.name]);

    await act(() => sellsWheat(12));
    await type("pumba");

    await waitFor(() => expect(names()).toEqual([WHEAT.name, PUMBA.name]));
  });

  it("waits for the first count before it shows a list, and a scan does not", async () => {
    // Another tab in the middle of a long write to the sales: the count's read waits its turn behind it.
    let finish = () => {};
    const writing = db().transaction("rw", db().documents, async () => {
      await db().documents.count();
      await Dexie.waitFor(new Promise<void>((done) => (finish = done)), 20_000);
    });
    try {
      await theScreen();
      // The bag's own code: read from the products alone, so it answers at once.
      await type("6201234500012");
      await product(PUMBA.name);

      await type("pum");
      // The scan's answer goes as the words settle. With no wait for the count, theirs would follow in about 0.2 s:
      // looked for over a whole second, so this can't pass by being early. In short waits, as the screen draws only at
      // the end of each `act`: one long wait would hold its next step back, and pass whatever the code did.
      await waitFor(() => expect(screen.queryByText(PUMBA.name)).toBeNull(), {
        timeout: 3000,
      });
      for (let waited = 0; waited < 1000; waited += 100) {
        await act(() => new Promise((done) => setTimeout(done, 100)));
        expect(
          screen.queryByRole("list", { name: "Bidhaa zilizopatikana" }),
        ).toBeNull();
      }
    } finally {
      finish();
      await writing;
    }

    // The count is in: the list comes by itself, with nothing typed again.
    await product(PUMBA.name);
    expect(names()).toEqual([PUMBA.name, WHEAT.name]);
  }, 15_000);

  it("never moves the list on show, nor the keyboard in it, for a sale made in another tab", async () => {
    await theScreen();
    await type("pum");
    const bag = within(await product(PUMBA.name)).getByRole("button", {
      name: /Mfuko 50 kg/,
    });
    bag.focus();

    await act(() => sellsWheat(12));
    // The count's own read is over once a second one like it is; and a moment for the screen to draw it.
    await act(() => readSoldOften(db(), Date.now()));
    await act(() => new Promise((done) => setTimeout(done, 100)));

    expect(names()).toEqual([PUMBA.name, WHEAT.name]);
    // The very same button: a list taken away and drawn again would leave the keyboard nowhere.
    expect(document.activeElement).toBe(bag);
  });
});

describe("what can't be sold here", () => {
  it("shows another side's product, and where it is sold", async () => {
    await theScreen();
    await type("mashudu");

    const mashudu = await product("Mashudu ya alizeti");
    // The side's name, once the laptop's sides are read.
    expect(
      await within(mashudu).findByText("Haiuzwi upande huu: inauzwa Vyakula."),
    ).toBeDefined();
  });

  it("names its sides the language's own way: Vyakula na Pembejeo", async () => {
    // A third side, made up for this test, that sells Mashudu too.
    const PEMBEJEO = {
      ...VYAKULA_SIDE,
      id: "019a5e00-0000-7000-8000-000000000391",
      code: "P",
      name: "Pembejeo",
    };
    await db().side.put(PEMBEJEO);
    await db().product_side.put({
      ...MASHUDU_ON_VYAKULA,
      id: "019a5e00-0000-7000-8000-000000000392",
      side: PEMBEJEO.id,
    });
    await theScreen();
    await type("mashudu");

    const mashudu = await product("Mashudu ya alizeti");
    expect(
      await within(mashudu).findByText(
        "Haiuzwi upande huu: inauzwa Vyakula na Pembejeo.",
      ),
    ).toBeDefined();
  });

  it("shows a kipimo with no price as having none", async () => {
    await theScreen();
    await type("chumvi");

    const chumvi = await product("Chumvi ya mifugo");
    expect(within(chumvi).getByText("Haina bei")).toBeDefined();
    // Never delivered to Dawa: no total on the laptop, so its stock is 0, never unknown.
    expect(within(chumvi).getByText("Mzigo: kilo 0")).toBeDefined();
  });
});

describe("kept fresh", () => {
  it("shows a new stock total a pull brings while the list is on show", async () => {
    await theScreen();
    await type("pum");
    const pumba = await product("Pumba ya mahindi");

    // The lorry's 10 bags reach Dawa's shelf, and the next pull brings the new total.
    await act(() =>
      db().stock_balance.put({ ...PUMBA_STOCK, quantity: "1835.500" }),
    );

    expect(
      await within(pumba).findByText("Mzigo: mifuko 36 + kilo 35.5"),
    ).toBeDefined();
  });
});
