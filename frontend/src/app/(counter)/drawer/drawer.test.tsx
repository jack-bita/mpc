// drawer.test.tsx — the Droo page (CASH-1): closed, with Fungua droo and its sheet, or open, with when, who and how
// much; an amount typed is seen again in large print; 0 is taken, an empty box isn't; nothing is asked of the server,
// so it works the same with no internet; and only for whoever may count this side's drawer.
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
import { setLanguage } from "@/i18n/language";
import { counterIsQuiet } from "@/offline/busy";
import { DAY_CHECK_EVERY } from "@/offline/clock-today";
import { LAST_DEVICE_SEQ } from "@/offline/sync/meta";
import { shopDatabase } from "@/offline/this-shop";
import { DAWA, DAWA_LAPTOP } from "@/test/devices";
import { swahiliIn } from "@/test/language";
import { staffRow, theLaptopKnows } from "@/test/laptop";
import { render } from "@/test/render";
import { DAWA_DRAWER, DAWA_OPENED, DAWA_SIDE } from "@/test/shop-lists";

import CounterLayout from "../layout";
import DrawerPage from "./page";

// Two sellers on Dawa who may count its drawer, and one who may only sell. Fake people.
const counts = {
  every_side: [],
  sides: [{ side: DAWA.id, permissions: ["drawer.count"] }],
};
const ASHA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c2", "Asha Mfano", "Asha"),
  permissions: counts,
};
const JUMA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c3", "Juma Mfano", "Juma"),
  permissions: counts,
};
const NEEMA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c4", "Neema Mfano", "Neema"),
  permissions: {
    every_side: [],
    sides: [
      { side: DAWA.id, permissions: ["sale.write", "sale.take_payment"] },
    ],
  },
};

/** 07:12 in Arusha on Saturday 19 December, by the laptop's clock. */
const MORNING = new Date("2026-12-19T04:12:00Z");

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

/** The page inside the counter's frame, with `who` logged in at the home page before it opened. */
async function thePage(who: typeof ASHA = ASHA): Promise<HTMLElement> {
  arriveAtCounter(who, 15, "server");
  const { container } = render(
    <CounterLayout>
      <DrawerPage />
    </CounterLayout>,
  );
  await screen.findByRole("heading", { level: 1, name: "Droo" });
  return container;
}

/** The page's words, its spaces plain: money is written with a space of its own kind. */
const words = (element: HTMLElement) =>
  element.textContent.replace(/\s+/g, " ");

/** Waits for the page to say `sentence`: a name is read from the laptop a moment after the drawer. */
const says = (page: HTMLElement, sentence: string) =>
  waitFor(() => expect(words(page)).toContain(sentence));

const CLOSED = "Droo ya Dawa bado haijafunguliwa leo.";

/** The sheet, opened from the closed page's button: its parts are fetched at the tap. */
async function theSheet() {
  fireEvent.click(await screen.findByRole("button", { name: "Fungua droo" }));
  // Longer than the usual second: the first tap of the run fetches the sheet's file.
  const sheet = await screen.findByRole(
    "dialog",
    { name: "Fungua droo" },
    { timeout: 5000 },
  );
  const inside = within(sheet);
  return {
    sheet,
    type: (amount: string) =>
      fireEvent.change(inside.getByLabelText("Pesa zilizomo"), {
        target: { value: amount },
      }),
    box: () => inside.getByLabelText("Pesa zilizomo"),
    open: () => fireEvent.click(inside.getByRole("button", { name: "Fungua" })),
    cancel: () =>
      fireEvent.click(inside.getByRole("button", { name: "Ghairi" })),
  };
}

beforeEach(async () => {
  // The clock alone: the test database runs on timers that must stay real (SYNC-10).
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["Date"] });
  vi.setSystemTime(MORNING);
  // Any call to the server fails: the counter works on the laptop alone (rule 5).
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  saveDevice(DAWA_LAPTOP);
  await theLaptopKnows(ASHA, JUMA, NEEMA);
  await db().side.put(DAWA_SIDE);
  await db().payment_account.put(DAWA_DRAWER);
  await db().meta.put({ key: LAST_DEVICE_SEQ, value: 57 });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("opening the drawer in the morning", () => {
  it("opens it with the cash counted, offline, then says when, who and how much", async () => {
    const page = await thePage();
    expect(await screen.findByText(CLOSED)).toBeDefined();

    const { sheet, type, open } = await theSheet();
    expect(words(sheet)).toContain(
      "Hesabu pesa zilizomo kwenye droo sasa, kisha andika jumla yake.",
    );
    type("20,000");
    open();

    expect(await screen.findByText("Droo ya Dawa imefunguliwa.")).toBeDefined();
    await says(page, "Leo saa 07:12 asubuhi · Asha · TSh 20,000");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.queryByRole("button", { name: "Fungua droo" })).toBeNull();
    expect(await db().documents.toArray()).toMatchObject([
      {
        type: "drawer_opening",
        created_by: ASHA.id,
        payload: { account: DAWA_DRAWER.id, opening_cash: "20000" },
      },
    ]);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("hands the keyboard to the line that says it is open, as its button is gone", async () => {
    await thePage();
    const { type, open } = await theSheet();
    type("20000");
    open();

    const opened = await screen.findByText("Droo ya Dawa imefunguliwa.");
    await waitFor(() => expect(document.activeElement).toBe(opened));
  });

  it("shows the amount again in large print, so a zero too many is seen", async () => {
    await thePage();
    const { sheet, type } = await theSheet();
    expect(words(sheet)).not.toContain("TSh");

    type("200000");
    expect(words(sheet)).toContain("TSh 200,000");
    type("20000");
    expect(words(sheet)).toContain("TSh 20,000");
    // Half a comma's worth is no amount yet: nothing is shown for it, rather than a guess.
    type("20,0");
    expect(words(sheet)).not.toContain("TSh");
  });

  it("takes 0, an empty drawer that was counted", async () => {
    const page = await thePage();
    const { type, open } = await theSheet();
    type("0");
    open();

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    await says(page, "Asha · TSh 0");
  });

  it.each([
    // Never read as 0: nobody counted.
    ["", "Andika kiasi cha pesa. Kama droo haina kitu, andika 0."],
    ["20,00", "Andika shilingi nzima kwa tarakimu, mfano 20,000."],
    ["20000.50", "Andika shilingi nzima kwa tarakimu, mfano 20,000."],
  ])("doesn't take %j, and says why by the box", async (typed, why) => {
    await thePage();
    const { type, open, box, sheet } = await theSheet();
    if (typed !== "") type(typed);
    open();

    expect(await within(sheet).findByText(why)).toBeDefined();
    expect(box().getAttribute("aria-invalid")).toBe("true");
    expect(await db().documents.count()).toBe(0);
    // Typed again, the complaint goes.
    type("20000");
    expect(within(sheet).queryByText(why)).toBeNull();
  });

  it.each([
    // A packet scanned while the sheet is open: the scanner types its code in the box and presses Enter.
    ["62012345"],
    ["620123450001"],
    ["6201234500012"],
    // A zero or two too many.
    ["10,000,000"],
  ])(
    "never opens the drawer with %s: too much for any morning",
    async (typed) => {
      await thePage();
      const { type, box, sheet } = await theSheet();
      type(typed);
      const form = box().closest("form");
      if (form === null) throw new Error("the box is in no form");
      fireEvent.submit(form);

      expect(
        within(sheet).getByText("Kiasi hiki ni kikubwa mno. Hesabu tena."),
      ).toBeDefined();
      expect(box().getAttribute("aria-invalid")).toBe("true");
      // Never shown again in large print, as if it were an amount to agree to.
      expect(words(sheet)).not.toContain("TSh");
      // Time for a save to land, were there one.
      await act(() => new Promise((done) => setTimeout(done, 50)));
      expect(await db().documents.count()).toBe(0);

      // Put right, it opens.
      type("20000");
      expect(within(sheet).queryByText(/^Kiasi hiki/)).toBeNull();
      fireEvent.submit(form);
      await screen.findByText("Droo ya Dawa imefunguliwa.");
    },
  );

  it.each([
    // A packet's short code: read as a number it is 1,234,565, under the most a morning may hold.
    ["01234565"],
    ["0012345678905"],
    // Typed by hand: nobody writes 20,000 this way, and an empty drawer is one 0.
    ["020000"],
    ["00"],
  ])(
    "never opens the drawer with %s: no amount starts with 0",
    async (typed) => {
      await thePage();
      const { type, box, sheet } = await theSheet();
      type(typed);
      const form = box().closest("form");
      if (form === null) throw new Error("the box is in no form");
      fireEvent.submit(form);

      expect(
        within(sheet).getByText(
          "Kiasi hakianzi na 0. Andika tena, mfano 20,000.",
        ),
      ).toBeDefined();
      expect(box().getAttribute("aria-invalid")).toBe("true");
      expect(words(sheet)).not.toContain("TSh");
      // Time for a save to land, were there one.
      await act(() => new Promise((done) => setTimeout(done, 50)));
      expect(await db().documents.count()).toBe(0);

      // Put right, it opens.
      type("20000");
      expect(within(sheet).queryByText(/^Kiasi hakianzi/)).toBeNull();
      fireEvent.submit(form);
      await screen.findByText("Droo ya Dawa imefunguliwa.");
    },
  );

  it("takes the most a morning may hold, 9,999,999", async () => {
    const page = await thePage();
    const { type, open } = await theSheet();
    type("9,999,999");
    open();

    await says(page, "Asha · TSh 9,999,999");
  });

  it("saves one opening for two quick taps", async () => {
    await thePage();
    const { type, open } = await theSheet();
    type("20000");
    open();
    open();

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    expect(await db().documents.count()).toBe(1);
  });

  it("keeps an update waiting while the sheet is open, so what she typed isn't lost", async () => {
    await thePage();
    expect(await counterIsQuiet()).toBe(true);
    const { cancel } = await theSheet();
    expect(await counterIsQuiet()).toBe(false);

    cancel();
    await waitFor(async () => expect(await counterIsQuiet()).toBe(true));
  });

  it("saves nothing on Ghairi, and forgets what was typed", async () => {
    await thePage();
    const { type, cancel } = await theSheet();
    type("99999");
    cancel();

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await db().documents.count()).toBe(0);
    expect(screen.getByText(CLOSED)).toBeDefined();
    // The keyboard is back on the button, where she was.
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Fungua droo" }),
      ),
    );
    const again = await theSheet();
    expect((again.box() as HTMLInputElement).value).toBe("");
  });

  it("says to wait on a laptop with no first sync yet, and keeps what she typed", async () => {
    await db().meta.delete(LAST_DEVICE_SEQ);
    await thePage();
    const { type, open, box, sheet } = await theSheet();
    type("20000");
    open();

    expect(
      await within(sheet).findByText(/^Subiri kidogo: kompyuta hii bado/),
    ).toBeDefined();
    expect((box() as HTMLInputElement).value).toBe("20000");
  });

  it("says it wasn't saved when the laptop couldn't keep it", async () => {
    // A full disk, say.
    const said = vi.spyOn(console, "error").mockReturnValue();
    vi.spyOn(db().documents, "add").mockRejectedValue(new Error("disk full"));
    await thePage();
    const { type, open, sheet } = await theSheet();
    type("20000");
    open();

    expect(
      await within(sheet).findByText(
        "Droo haikufunguliwa. Jaribu tena; ikishindikana tena, mwambie meneja.",
      ),
    ).toBeDefined();
    expect(said).toHaveBeenCalled();
  });
});

describe("midnight passing in the very moment of the save", () => {
  it("lets go of the sheet, so the new day's drawer can be opened with it", async () => {
    // The day is worked out again every minute, on a clock the test moves: it has to pass midnight.
    vi.useFakeTimers({
      shouldAdvanceTime: true,
      toFake: ["Date", "setInterval", "clearInterval"],
    });
    vi.setSystemTime(new Date("2026-12-19T20:59:59Z"));
    // The document has its moment, 23:59:59, and is being written as the day turns: it opens the day just gone.
    const { documents } = db();
    const add = documents.add.bind(documents);
    vi.spyOn(documents, "add").mockImplementationOnce((document) => {
      vi.setSystemTime(new Date("2026-12-19T21:00:01Z"));
      return add(document);
    });
    const page = await thePage();
    const { type, open, box, sheet } = await theSheet();
    type("20000");
    open();
    await waitFor(async () => expect(await documents.count()).toBe(1));

    await act(() => vi.advanceTimersByTimeAsync(DAY_CHECK_EVERY));
    // Still closed, as the opening was yesterday's; what she typed is there, and both buttons work again.
    const save = within(sheet).getByRole("button", { name: "Fungua" });
    await waitFor(() =>
      expect((save as HTMLButtonElement).disabled).toBe(false),
    );
    expect((box() as HTMLInputElement).value).toBe("20000");
    open();

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    await says(page, "Asha · TSh 20,000");
    expect(await documents.count()).toBe(2);
  });
});

describe("a drawer already open", () => {
  it("says who opened it on the side's other laptop", async () => {
    await db().drawer_session.put({ ...DAWA_OPENED, opened_by: JUMA.id });

    const page = await thePage();

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    await says(page, "Leo saa 07:12 asubuhi · Juma · TSh 20,000");
    expect(screen.queryByRole("button", { name: "Fungua droo" })).toBeNull();
  });

  it("never says how much should be in it now", async () => {
    // Whoever counts it tonight must count, not copy a number (M7).
    await db().drawer_session.put(DAWA_OPENED);

    const page = await thePage();

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    await says(page, "TSh 20,000");
    expect(words(page).match(/TSh/g)).toHaveLength(1);
  });

  it("closes the sheet by itself when a sync brings the other laptop's opening", async () => {
    await thePage();
    const { type } = await theSheet();
    type("20");
    await db().drawer_session.put({ ...DAWA_OPENED, opened_by: JUMA.id });

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await db().documents.count()).toBe(0);
  });

  it("names someone no longer on the laptop as unknown", async () => {
    await db().drawer_session.put({
      ...DAWA_OPENED,
      opened_by: "019a5e00-0000-7000-8000-0000000000cf",
    });

    const page = await thePage();

    await screen.findByText("Droo ya Dawa imefunguliwa.");
    await says(page, "· Mfanyakazi asiyejulikana ·");
  });
});

describe("a drawer she can't open", () => {
  it("isn't offered to someone who may not count this side's drawer", async () => {
    // Neema typed the address: the welcome shows her no button.
    await thePage(NEEMA);

    expect(
      await screen.findByText(
        "Huna ruhusa ya kufungua droo ya upande huu. Mwenye duka anaweza kukupa ruhusa hiyo.",
      ),
    ).toBeDefined();
    expect(screen.queryByRole("button", { name: "Fungua droo" })).toBeNull();
    expect(screen.queryByText(CLOSED)).toBeNull();
  });

  it("isn't there on a side with no cash drawer, and she is told whom to ask", async () => {
    await db().payment_account.clear();
    await thePage();

    expect(
      await screen.findByText(
        "Upande huu hauna droo ya pesa kwenye kompyuta hii. Mwambie meneja.",
      ),
    ).toBeDefined();
    expect(screen.queryByRole("button", { name: "Fungua droo" })).toBeNull();
  });
});

describe("an opening the server refused", () => {
  it("is named under the drawer, which asks to be opened again", async () => {
    await thePage();
    const { type, open } = await theSheet();
    type("20000");
    open();
    await screen.findByText("Droo ya Dawa imefunguliwa.");
    const [row] = await db().outbox.toArray();
    await db().outbox.update(row?.id ?? "", {
      status: "needs_attention",
      last_error: "invalid",
    });

    expect(await screen.findByText(CLOSED)).toBeDefined();
    const warning = await screen.findByRole("alert", {
      name: "Kumbukumbu zilizokataliwa na seva",
    });
    expect(words(warning)).toContain(
      "Asha: Kufungua droo, TSh 20,000, saa 07:12 asubuhi",
    );
  });
});

describe("in English", () => {
  it("says every word of the page and its sheet in English", async () => {
    await db().staff.update(ASHA.id, { language: "en" });
    setLanguage("en");
    arriveAtCounter({ ...ASHA, language: "en" }, 15, "server");
    const { container } = render(
      <CounterLayout>
        <DrawerPage />
      </CounterLayout>,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Open the drawer" }),
    );
    const sheet = await screen.findByRole("dialog");
    expect(swahiliIn(sheet)).toEqual([]);
    fireEvent.change(within(sheet).getByRole("textbox"), {
      target: { value: "20000" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Open" }));

    await screen.findByText("Dawa's drawer is open.");
    await says(container, "Today at 07:12 · Asha · TSh 20,000");
    expect(swahiliIn(container)).toEqual([]);
  });
});
