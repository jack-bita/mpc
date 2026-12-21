// sale-find.test.tsx — the Uza screen's search (SALE-3): what a typed text or a scanned code finds, each product with
// its stock on this laptop's side and each kipimo at today's price; a close answer said as close; another side's
// product, and a kipimo with no price, shown for what they are. Fake data: every product, price and number is made up.
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveDevice } from "@/features/devices/this-device";
import { arriveAtCounter } from "@/features/login/at-the-counter";
import { SELLING_KEYS } from "@/features/sales/may-sell";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import type {
  PriceRow,
  ProductRow,
  ProductSideRow,
  SellingUnitRow,
  SideRow,
} from "@/offline/db";
import { shopDatabase } from "@/offline/this-shop";
import { DAWA, DAWA_LAPTOP, VYAKULA } from "@/test/devices";
import { staffRow, theLaptopKnows } from "@/test/laptop";
import { render } from "@/test/render";
import {
  DAWA_SIDE,
  KILO_1400,
  PUMBA,
  PUMBA_KILO,
  PUMBA_ON_DAWA,
  PUMBA_STOCK,
} from "@/test/shop-lists";

import CounterLayout from "../layout";
import SalePage from "./page";

/** Asha sells on Dawa: both keys there. */
const ASHA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c2", "Asha Mfano", "Asha"),
  permissions: {
    every_side: [],
    sides: [{ side: DAWA.id, permissions: [...SELLING_KEYS] }],
  },
};

const VYAKULA_SIDE: SideRow = {
  ...DAWA_SIDE,
  id: VYAKULA.id,
  code: "F",
  name: "Vyakula",
  band: "striped",
};

/** Pumba's bag of 50 kg, beside its kilo, with the code printed on the bag. */
const PUMBA_BAG: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000301",
  name: "Mfuko 50 kg",
  word_one: "mfuko",
  word_many: "mifuko",
  factor: "50.000",
  is_weighed: false,
  barcode: "6201234500012",
  is_default: false,
};
const BAG_65000: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000302",
  selling_unit: PUMBA_BAG.id,
  retail: "65000.00",
};
/** Meneja raised the kilo to 1,450 from tomorrow: the laptop has the row today, and must not sell at it yet. */
const KILO_1450_TOMORROW: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000303",
  retail: "1450.00",
  effective_from: "2026-12-22",
};

/** Sunflower cake, sold on Vyakula only. */
const MASHUDU: ProductRow = {
  ...PUMBA,
  id: "019a5e00-0000-7000-8000-000000000311",
  name: "Mashudu ya alizeti",
  other_names: [],
};
const MASHUDU_ON_VYAKULA: ProductSideRow = {
  ...PUMBA_ON_DAWA,
  id: "019a5e00-0000-7000-8000-000000000312",
  product: MASHUDU.id,
  side: VYAKULA.id,
};

/** Cattle salt on Dawa, whose kilo has no price yet. */
const CHUMVI: ProductRow = {
  ...PUMBA,
  id: "019a5e00-0000-7000-8000-000000000321",
  name: "Chumvi ya mifugo",
  other_names: [],
};
const CHUMVI_ON_DAWA: ProductSideRow = {
  ...PUMBA_ON_DAWA,
  id: "019a5e00-0000-7000-8000-000000000322",
  product: CHUMVI.id,
};
const CHUMVI_KILO: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000323",
  product: CHUMVI.id,
};

/** 10:00 in Arusha, 21 December 2026, by the laptop's clock. */
const MORNING = new Date("2026-12-21T07:00:00Z");

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);
/** Money as the screen writes it, its spaces plain, as Testing Library reads the page's. */
const tsh = (amount: string) =>
  formatMoney(new Decimal(amount)).replace(/\s+/g, " ");

/** The screen, inside the counter's frame, with Asha logged in at the home page. */
async function theScreen() {
  arriveAtCounter(ASHA, 15, "server");
  render(
    <CounterLayout>
      <SalePage />
    </CounterLayout>,
  );
  return screen.findByRole("searchbox", { name: "Tafuta bidhaa" });
}

/** Types `text` into the box, as Asha or a scanner does. */
async function type(text: string) {
  const box = await screen.findByRole("searchbox", { name: "Tafuta bidhaa" });
  fireEvent.change(box, { target: { value: text } });
}

/** The found product named `name`, once the search has settled. */
const product = (name: string) =>
  screen.findByRole("listitem", { name }, { timeout: 3000 });

beforeEach(async () => {
  // The clock alone: the test database (fake-indexeddb) runs on setImmediate, which must stay real (SYNC-10).
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["Date"] });
  vi.setSystemTime(MORNING);
  saveDevice(DAWA_LAPTOP);
  await theLaptopKnows(ASHA);
  await db().side.bulkPut([DAWA_SIDE, VYAKULA_SIDE]);
  await db().product.bulkPut([PUMBA, MASHUDU, CHUMVI]);
  await db().product_side.bulkPut([
    PUMBA_ON_DAWA,
    MASHUDU_ON_VYAKULA,
    CHUMVI_ON_DAWA,
  ]);
  await db().selling_unit.bulkPut([
    PUMBA_KILO,
    PUMBA_BAG,
    {
      ...PUMBA_KILO,
      id: "019a5e00-0000-7000-8000-000000000313",
      product: MASHUDU.id,
    },
    CHUMVI_KILO,
  ]);
  await db().price.bulkPut([KILO_1400, BAG_65000, KILO_1450_TOMORROW]);
  // 1,335.5 kg of pumba on Dawa's shelf (E1's end).
  await db().stock_balance.put(PUMBA_STOCK);
});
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
