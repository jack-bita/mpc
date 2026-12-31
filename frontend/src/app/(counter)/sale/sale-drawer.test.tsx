// sale-drawer.test.tsx — the Uza screen waits for the drawer (CASH-1): while this side's drawer isn't open today, it
// asks for it, with the Droo page's own sheet, and sells once it is open; asked between two sales, never over one, past
// midnight too; and someone who may not open it reads whom to ask. Fake data: every product and amount is made up.
import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { setLanguage } from "@/i18n/language";
import { DAY_CHECK_EVERY } from "@/offline/clock-today";
import { arriveAtCounter } from "@/features/login/at-the-counter";
import { SELLING_KEYS } from "@/features/sales/may-sell";
import { DAWA } from "@/test/devices";
import { swahiliIn } from "@/test/language";
import { theLaptopKnows } from "@/test/laptop";
import { render } from "@/test/render";
import { DAWA_DRAWER } from "@/test/shop-lists";

import CounterLayout from "../layout";
import SalePage from "./page";
import {
  ASHA as SELLS_ONLY,
  db,
  fillTheLaptop,
  OPENED_TODAY,
  product,
  type,
} from "./test-shop";

/** Asha sells on Dawa, and may count its drawer, so open it too. */
const ASHA = {
  ...SELLS_ONLY,
  permissions: {
    every_side: [],
    sides: [{ side: DAWA.id, permissions: [...SELLING_KEYS, "drawer.count"] }],
  },
};

const CLOSED = "Droo ya Dawa bado haijafunguliwa leo.";
const FIRST = "Fungua droo kwanza, kisha uuze.";
const ASK = "Mwambie meneja aifungue kwanza, kisha uuze.";

const search = () => screen.queryByRole("searchbox", { name: "Tafuta bidhaa" });
const openButton = () => screen.queryByRole("button", { name: "Fungua droo" });
const bagLine = () =>
  screen.queryByRole("textbox", {
    name: "Idadi: Pumba ya mahindi · Mfuko 50 kg",
  });

/** The screen inside the counter's frame, with `who` logged in at the home page. */
async function uza(who: typeof ASHA = ASHA): Promise<HTMLElement> {
  arriveAtCounter(who, 15, "server");
  const { container } = render(
    <CounterLayout>
      <SalePage />
    </CounterLayout>,
  );
  await screen.findByRole("heading", { level: 1, name: "Uza" });
  return container;
}

/** Opens the drawer from the screen's own button, with `cash` counted. */
async function opensTheDrawer(cash: string) {
  fireEvent.click(await screen.findByRole("button", { name: "Fungua droo" }));
  // Longer than the usual second: the first tap of the run fetches the sheet's file.
  const sheet = within(
    await screen.findByRole(
      "dialog",
      { name: "Fungua droo" },
      { timeout: 5000 },
    ),
  );
  fireEvent.change(sheet.getByLabelText("Pesa zilizomo"), {
    target: { value: cash },
  });
  fireEvent.click(sheet.getByRole("button", { name: "Fungua" }));
}

/** A bag of pumba on the sale. */
async function addsABag() {
  await type("pum");
  const pumba = await product("Pumba ya mahindi");
  fireEvent.click(within(pumba).getByRole("button", { name: /^Mfuko 50 kg/ }));
  await waitFor(() => expect(bagLine()).not.toBeNull());
}

/** *Thibitisha*, once nothing holds it. */
async function confirms() {
  const button = screen.getByRole("button", { name: "Thibitisha" });
  await waitFor(() =>
    expect((button as HTMLButtonElement).disabled).toBe(false),
  );
  fireEvent.click(button);
  await screen.findByText(/^Mauzo yamehifadhiwa/);
}

beforeEach(async () => {
  await fillTheLaptop();
  await theLaptopKnows(ASHA);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("a morning with the drawer still closed", () => {
  beforeEach(() => db().drawer_session.clear());

  it("asks for the drawer in place of the sale, then sells, all offline", async () => {
    await uza();
    expect(await screen.findByText(CLOSED)).toBeDefined();
    expect(screen.getByText(FIRST)).toBeDefined();
    expect(search()).toBeNull();

    await opensTheDrawer("20,000");

    // The keyboard is in the search, ready for the first customer.
    await waitFor(() => {
      expect(search()).not.toBeNull();
      expect(document.activeElement).toBe(search());
    });
    expect(screen.queryByText(CLOSED)).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    await addsABag();
    await confirms();
    // The opening first, then the sale, in the order the push sends them.
    const sent = await db().outbox.orderBy("device_seq").toArray();
    expect(sent.map((row) => [row.device_seq, row.type])).toEqual([
      [58, "drawer_opening"],
      [59, "sale"],
    ]);
  });

  it("tells a seller who may not open it whom to ask, and lets her sell once it is open", async () => {
    await theLaptopKnows(SELLS_ONLY);
    await uza(SELLS_ONLY);
    expect(await screen.findByText(CLOSED)).toBeDefined();
    expect(screen.getByText(ASK)).toBeDefined();
    expect(screen.queryByText(FIRST)).toBeNull();
    expect(openButton()).toBeNull();
    expect(search()).toBeNull();

    // The manager opened it on the side's other laptop, and a sync brought it.
    await act(() => db().drawer_session.put(OPENED_TODAY));

    await waitFor(() => expect(search()).not.toBeNull());
    expect(screen.queryByText(ASK)).toBeNull();
  });

  it("asks again, with nothing sold, after Ghairi", async () => {
    await uza();
    fireEvent.click(await screen.findByRole("button", { name: "Fungua droo" }));
    const sheet = await screen.findByRole("dialog", undefined, {
      timeout: 5000,
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Ghairi" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText(CLOSED)).toBeDefined();
    await waitFor(() => expect(document.activeElement).toBe(openButton()));
    expect(search()).toBeNull();
  });

  it("says it in English too", async () => {
    await db().staff.update(ASHA.id, { language: "en" });
    setLanguage("en");
    arriveAtCounter({ ...ASHA, language: "en" }, 15, "server");
    const { container } = render(
      <CounterLayout>
        <SalePage />
      </CounterLayout>,
    );

    await screen.findByText("Open the drawer first, then sell.");
    expect(swahiliIn(container)).toEqual([]);
  });
});

describe("a side with no cash drawer at all", () => {
  it("isn't asked to open one: the sale says what is missing, as before", async () => {
    await db().payment_account.delete(DAWA_DRAWER.id);
    await uza();

    await waitFor(() => expect(search()).not.toBeNull());
    expect(openButton()).toBeNull();
  });
});

describe("the drawer's day ending with a customer at the counter", () => {
  /** 23:59:30 in Arusha on the 21st, the drawer open since the morning; the minute the day is worked out again at is
   * pretend too, so a test can pass midnight. */
  beforeEach(() => {
    vi.useFakeTimers({
      shouldAdvanceTime: true,
      toFake: ["Date", "setInterval", "clearInterval"],
    });
    vi.setSystemTime(new Date("2026-12-21T20:59:30Z"));
  });
  const midnightPasses = () =>
    act(() => vi.advanceTimersByTimeAsync(DAY_CHECK_EVERY));
  /** A bag on the sale, still there past midnight. */
  const aSaleOverMidnight = async () => {
    await waitFor(() => expect(search()).not.toBeNull());
    await addsABag();
    await midnightPasses();
  };

  it("never takes away a sale on the screen, and asks once it is kept", async () => {
    await uza();
    await waitFor(() => expect(search()).not.toBeNull());
    await addsABag();

    await midnightPasses();
    // Time for the new day's read to land: the bag is still there, and so is the search for the next product.
    await waitFor(() => expect(new Date().getUTCHours()).toBe(21));
    await act(() => new Promise((done) => setTimeout(done, 100)));
    expect(bagLine()).not.toBeNull();
    expect(search()).not.toBeNull();
    expect(screen.queryByText(CLOSED)).toBeNull();

    await confirms();
    // The green line, with the change to give back, stays; under it, the drawer, before the next customer.
    expect(await screen.findByText(CLOSED)).toBeDefined();
    expect(screen.getByText(/^Mauzo yamehifadhiwa/)).toBeDefined();
    expect(search()).toBeNull();

    await opensTheDrawer("87000");
    await waitFor(() => expect(document.activeElement).toBe(search()));
  });

  it("asks at midnight by itself when no sale is on the screen", async () => {
    await uza();
    await waitFor(() => expect(search()).not.toBeNull());

    await midnightPasses();

    expect(await screen.findByText(CLOSED)).toBeDefined();
    expect(search()).toBeNull();
    // The search she stood in is gone: Enter opens the drawer, with no hunt for the mouse (keyboard first, 03 §14).
    await waitFor(() => expect(document.activeElement).toBe(openButton()));
  });

  it.each([
    ["confirmed", confirms],
    [
      "emptied by its line's ✕",
      () => {
        fireEvent.click(screen.getByRole("button", { name: /^Ondoa/ }));
      },
    ],
    [
      "cleared from its sheet",
      async () => {
        fireEvent.click(
          screen.getByRole("button", { name: "Futa mauzo yote" }),
        );
        const sheet = await screen.findByRole("dialog", undefined, {
          timeout: 5000,
        });
        fireEvent.click(within(sheet).getByRole("button", { name: "Futa" }));
      },
    ],
  ])(
    "hands the keyboard to Fungua droo once the sale is %s",
    async (_how, ends) => {
      await uza();
      await aSaleOverMidnight();

      await ends();

      await screen.findByText(CLOSED);
      await waitFor(() => expect(document.activeElement).toBe(openButton()));
      // And it stays: a sheet moves the keyboard a moment after it goes.
      await act(() => new Promise((done) => setTimeout(done, 100)));
      expect(document.activeElement).toBe(openButton());
    },
  );

  it("hands it to the words for a seller with no button, so a screen reader reads whom to ask", async () => {
    await theLaptopKnows(SELLS_ONLY);
    await uza(SELLS_ONLY);
    await aSaleOverMidnight();

    await confirms();

    await screen.findByText(ASK);
    await waitFor(() =>
      expect(document.activeElement?.textContent).toBe(CLOSED + ASK),
    );
  });

  it("never takes the keyboard from where she put it", async () => {
    await uza();
    // The search has taken the keyboard first, or it would take it from Toka after.
    await waitFor(() => {
      expect(search()).not.toBeNull();
      expect(document.activeElement).toBe(search());
    });
    const leave = screen.getByRole("button", { name: "Toka" });
    leave.focus();

    await midnightPasses();

    await waitFor(() => expect(openButton()).not.toBeNull());
    // Time for the button to take it, were it to.
    await act(() => new Promise((done) => setTimeout(done, 100)));
    expect(document.activeElement).toBe(leave);
  });
});

describe("an opening the server refused", () => {
  it("leaves the sale on the screen, and asks for the drawer after it", async () => {
    await db().drawer_session.clear();
    await uza();
    await opensTheDrawer("20000");
    await waitFor(() => expect(search()).not.toBeNull());
    await addsABag();

    await act(async () => {
      const opening = (await db().outbox.toArray()).find(
        (row) => row.type === "drawer_opening",
      );
      await db().outbox.update(opening?.id ?? "", {
        status: "needs_attention",
        last_error: "invalid",
      });
    });

    // Named under the sale, which stays.
    await screen.findByRole("alert", {
      name: "Kumbukumbu zilizokataliwa na seva",
    });
    expect(bagLine()).not.toBeNull();
    await confirms();
    expect(await screen.findByText(CLOSED)).toBeDefined();
  });
});
