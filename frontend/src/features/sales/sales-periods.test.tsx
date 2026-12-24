// sales-periods.test.tsx — Mauzo by month, by year and by chosen dates (SALE-17): the kind of period picked in a sheet, a
// row per day or per month, each opening its own, ‹ › by the period on show, and the way back to the one before.
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { setLanguage } from "@/i18n/language";
import { useTestAddress } from "@/test/address";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import {
  dayTotals,
  decemberTotals,
  LAPTOPS_ROUTE,
  nothingSold,
  saleRow,
  SALES_ROUTE,
  salesPage,
  type SaleTotals,
  SEES_SALES,
  TODAY,
  TOTALS_ROUTE,
  yearTotals,
} from "@/test/sales";

import { SalesScreen } from "./sales-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const DECEMBER = "first=2026-12-01&last=2026-12-31&by=day";
const YEAR = "first=2026-01-01&last=2026-12-31&by=month";

/** Mauzo on its page: handed what the address asks for, and again each time it changes, as page.tsx does. */
function OnItsPage() {
  return <SalesScreen asked={useTestAddress()} />;
}

beforeEach(() => {
  open("/sales/");
  vi.useFakeTimers({ toFake: ["Date"] });
  // Wednesday 23 December, 18:00 in Arusha.
  vi.setSystemTime(new Date("2026-12-23T15:00:00Z"));
  answer("GET", "/api/auth/me/", { status: 200, body: SEES_SALES });
  answer("GET", SALES_ROUTE, {
    status: 200,
    body: salesPage([saleRow()]),
  });
  // No laptop to tell of: last-sent.test.tsx is about them.
  answer("GET", LAPTOPS_ROUTE, { status: 200, body: [] });
  theTotalsAre({
    [DECEMBER]: decemberTotals(),
    [YEAR]: yearTotals(),
    [`first=${TODAY}&last=${TODAY}&by=day`]: dayTotals(TODAY),
  });
});

afterEach(() => {
  vi.useRealTimers();
});

function open(address: string) {
  window.history.replaceState(null, "", address);
}

/** Each question about the totals with its own answer; any other, as a period nobody sold in. */
function theTotalsAre(answers: Record<string, SaleTotals>) {
  answer("GET", TOTALS_ROUTE, (request) => {
    const query = new URL(request.url).searchParams;
    return Response.json(
      answers[query.toString()] ?? nothingSold(query.get("first") ?? ""),
    );
  });
}

function asked(route: string): string[] {
  return sent
    .map((request) => new URL(request.url))
    .filter((url) => url.pathname === route)
    .map((url) => url.searchParams.toString());
}

function wordsOf(part: Element | null): string {
  return (part?.textContent ?? "").replace(/\u00a0/g, " ");
}

async function lines(name: string): Promise<string[]> {
  return within(await screen.findByRole("list", { name }))
    .getAllByRole("listitem")
    .map(wordsOf);
}

const thePeriod = async () =>
  wordsOf(await screen.findByRole("heading", { level: 2 }));

/** The sheet, opened by a tap on the period's name. */
async function openTheSheet(): Promise<HTMLElement> {
  const heading = await screen.findByRole("heading", { level: 2 });
  fireEvent.click(within(heading).getByRole("button"));
  return screen.findByRole("dialog", { name: "Onyesha mauzo ya" });
}

function pick(sheet: HTMLElement, kind: string) {
  fireEvent.click(within(sheet).getByRole("radio", { name: kind }));
}

function type(sheet: HTMLElement, label: string, value: string) {
  fireEvent.change(within(sheet).getByLabelText(label), { target: { value } });
}

function show(sheet: HTMLElement) {
  fireEvent.click(within(sheet).getByRole("button", { name: "Onyesha" }));
}

describe("the sheet", () => {
  it("shows the month of the day on show, a row per day that sold, and keeps it in the address", async () => {
    render(<OnItsPage />);

    const sheet = await openTheSheet();
    // It starts on what the page shows.
    expect(
      within(sheet)
        .getByRole("radio", { name: "Siku" })
        .getAttribute("aria-checked"),
    ).toBe("true");
    pick(sheet, "Mwezi");
    show(sheet);

    expect(await lines("Siku zenye mauzo")).toEqual([
      "Jumatano 23/12 mauzo 5 281,500",
      "Jumatatu 14/12 mauzo 4 418,500",
    ]);
    expect(await thePeriod()).toBe("Desemba 2026");
    expect(await lines("Jumla ya kila upande")).toEqual([
      "Dawa mauzo 5 TSh 120,000",
      "Vyakula mauzo 4 TSh 580,000",
    ]);
    expect(window.location.search).toBe("?month=2026-12");
    expect(asked(TOTALS_ROUTE).at(-1)).toBe(DECEMBER);
    // A month has no list of sales, so none is asked for beyond today's own.
    expect(asked(SALES_ROUTE)).toEqual([`day=${TODAY}`]);
    // The sheet is gone, and the keyboard is back where it was opened.
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Desemba 2026" }),
      ),
    );
  });

  it("shows a year, a row per month that sold", async () => {
    render(<OnItsPage />);

    const sheet = await openTheSheet();
    pick(sheet, "Mwaka");
    show(sheet);

    expect(await lines("Miezi yenye mauzo")).toEqual([
      "Desemba mauzo 9 700,000",
      "Novemba mauzo 1,281 4,950,000",
    ]);
    expect(await thePeriod()).toBe("Mwaka 2026");
    expect(window.location.search).toBe("?year=2026");
    expect(asked(TOTALS_ROUTE).at(-1)).toBe(YEAR);
  });

  it("shows the days between two dates, which no arrow moves", async () => {
    theTotalsAre({
      "first=2026-12-10&last=2026-12-20&by=day": decemberTotals({
        first: "2026-12-10",
        last: "2026-12-20",
        rows: [{ date: "2026-12-14", count: 4, total: "418500.00" }],
      }),
    });
    render(<OnItsPage />);

    const sheet = await openTheSheet();
    // The two boxes belong to Tarehe alone.
    expect(within(sheet).queryByLabelText("Kuanzia")).toBeNull();
    pick(sheet, "Tarehe");
    const value = (label: string) =>
      (within(sheet).getByLabelText(label) as HTMLInputElement).value;
    expect([value("Kuanzia"), value("Hadi")]).toEqual(["2026-12-01", TODAY]);
    type(sheet, "Kuanzia", "2026-12-10");
    type(sheet, "Hadi", "2026-12-20");
    show(sheet);

    expect(await lines("Siku zenye mauzo")).toEqual([
      "Jumatatu 14/12 mauzo 4 418,500",
    ]);
    expect(await thePeriod()).toBe("10/12/2026 hadi 20/12/2026");
    expect(window.location.search).toBe("?first=2026-12-10&last=2026-12-20");
    expect(
      screen.queryByRole("button", { name: /iliyotangulia|uliopita/ }),
    ).toBeNull();
  });

  it("shows one day's sales when both dates are the same", async () => {
    render(<OnItsPage />);

    const sheet = await openTheSheet();
    pick(sheet, "Tarehe");
    type(sheet, "Kuanzia", "2026-12-21");
    type(sheet, "Hadi", "2026-12-21");
    show(sheet);

    expect(await screen.findByText("Asha · Dawa")).toBeTruthy();
    expect(await thePeriod()).toBe("Jumatatu 21/12");
    expect(window.location.search).toBe("?day=2026-12-21");
  });

  it.each([
    [
      "Hadi before Kuanzia",
      "2026-12-20",
      "2026-12-10",
      "Hadi",
      "Hadi iko kabla ya Kuanzia.",
    ],
    [
      "more than a year",
      "2025-12-01",
      "2026-12-20",
      "Hadi",
      "Chagua siku zisizozidi mwaka mmoja.",
    ],
    [
      "a day to come",
      "2026-12-10",
      "2026-12-24",
      "Hadi",
      "Siku hii bado haijafika.",
    ],
    ["an empty box", "", "2026-12-20", "Kuanzia", "Jaza sehemu hii."],
    [
      "a year typed short",
      "0026-12-10",
      "2026-12-20",
      "Kuanzia",
      "Siku hii si sahihi.",
    ],
  ])(
    "refuses %s beside its box, and asks nothing",
    async (_, first, last, box, why) => {
      render(<OnItsPage />);
      const sheet = await openTheSheet();
      const before = asked(TOTALS_ROUTE).length;
      pick(sheet, "Tarehe");
      type(sheet, "Kuanzia", first);
      type(sheet, "Hadi", last);
      show(sheet);

      const refused = within(sheet).getByLabelText(box);
      expect(refused.getAttribute("aria-invalid")).toBe("true");
      expect(within(sheet).getByText(why)).toBeTruthy();
      expect(asked(TOTALS_ROUTE)).toHaveLength(before);
      expect(window.location.search).toBe("");
    },
  );

  it("leaves the page as it was on Ghairi", async () => {
    render(<OnItsPage />);
    const sheet = await openTheSheet();
    pick(sheet, "Mwaka");

    fireEvent.click(within(sheet).getByRole("button", { name: "Ghairi" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await thePeriod()).toBe("Leo, Jumatano 23/12");
    expect(window.location.search).toBe("");
  });
});

describe("a row", () => {
  it("opens its own day from a month, and its own month from a year", async () => {
    open("/sales/?month=2026-12");
    const { unmount } = render(<OnItsPage />);
    expect(
      (
        await screen.findByRole("link", { name: "Jumatatu 14/12" })
      ).getAttribute("href"),
    ).toMatch(/^\/sales\/?\?day=2026-12-14$/);
    unmount();

    open("/sales/?year=2026");
    render(<OnItsPage />);
    expect(
      (await screen.findByRole("link", { name: "Novemba" })).getAttribute(
        "href",
      ),
    ).toMatch(/^\/sales\/?\?month=2026-11$/);
  });

  it("is a step the browser's back undoes: from the day to its month", async () => {
    open("/sales/?month=2026-12");
    render(<OnItsPage />);
    const row = await screen.findByRole("link", { name: "Jumatano 23/12" });
    row.focus();

    // What Next.js does with the link, outside a running app: another address, one page more in the history.
    act(() => window.history.pushState(null, "", `/sales/?day=${TODAY}`));

    expect(await screen.findByText("Asha · Dawa")).toBeTruthy();
    expect(await thePeriod()).toBe("Leo, Jumatano 23/12");
    // The tapped row went with its list, so the keyboard goes to the period's name, not to the top of the page.
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Leo, Jumatano 23/12" }),
    );

    act(() => window.history.back());

    await waitFor(async () => expect(await thePeriod()).toBe("Desemba 2026"));
    expect(await lines("Siku zenye mauzo")).toHaveLength(2);
  });
});

describe("‹ › by the period on show", () => {
  it("moves a month at a time, and stops at this month", async () => {
    // Pushed, so this is the last page of the tab's history: a test before this one went back, and a step added there
    // would take the place of the page after it, and leave the count as it was.
    window.history.pushState(null, "", "/sales/?month=2026-12");
    render(<OnItsPage />);
    await screen.findByRole("list", { name: "Siku zenye mauzo" });
    const after = () => screen.getByRole("button", { name: "Mwezi unaofuata" });
    expect(after().getAttribute("aria-disabled")).toBe("true");

    const steps = window.history.length;
    fireEvent.click(screen.getByRole("button", { name: "Mwezi uliopita" }));

    expect(await screen.findByText("Hakuna mauzo mwezi huu.")).toBeTruthy();
    // No step to come back from: the back arrow leaves Mauzo, whatever months ‹ passed.
    expect(window.history.length).toBe(steps);
    expect(await thePeriod()).toBe("Novemba 2026");
    expect(window.location.search).toBe("?month=2026-11");
    expect(after().getAttribute("aria-disabled")).not.toBe("true");
  });

  it("counts every tap, though the page has not drawn the one before yet", async () => {
    render(<OnItsPage />);
    await screen.findByText("Asha · Dawa");

    // One act: React draws once, after all three, as a slow phone does under quick taps.
    act(() => {
      const before = screen.getByRole("button", { name: "Siku iliyotangulia" });
      fireEvent.click(before);
      fireEvent.click(before);
      fireEvent.click(before);
    });

    expect(await thePeriod()).toBe("Jumapili 20/12");

    // And never past today, however many.
    act(() => {
      const after = screen.getByRole("button", { name: "Siku inayofuata" });
      for (let tap = 0; tap < 5; tap += 1) fireEvent.click(after);
    });
    expect(await thePeriod()).toBe("Leo, Jumatano 23/12");
    expect(window.location.search).toBe(`?day=${TODAY}`);
  });

  it("moves a year at a time, and stops at this year", async () => {
    open("/sales/?year=2026");
    render(<OnItsPage />);
    await screen.findByRole("list", { name: "Miezi yenye mauzo" });
    expect(
      screen
        .getByRole("button", { name: "Mwaka unaofuata" })
        .getAttribute("aria-disabled"),
    ).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "Mwaka uliopita" }));

    expect(await screen.findByText("Hakuna mauzo mwaka huu.")).toBeTruthy();
    expect(await thePeriod()).toBe("Mwaka 2025");
    expect(asked(TOTALS_ROUTE).at(-1)).toBe(
      "first=2025-01-01&last=2025-12-31&by=month",
    );
  });
});

describe("a period that sold nothing, or can't be read", () => {
  it("says so for chosen dates", async () => {
    open("/sales/?first=2026-10-01&last=2026-10-05");
    render(<OnItsPage />);

    expect(await screen.findByText("Hakuna mauzo siku hizi.")).toBeTruthy();
  });

  it("says why a month failed, never that nobody sold, and asks again", async () => {
    answer("GET", TOTALS_ROUTE, refusal(404, "not_found"));
    open("/sales/?month=2026-12");
    render(<OnItsPage />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText("Hakuna mauzo mwezi huu.")).toBeNull();

    theTotalsAre({ [DECEMBER]: decemberTotals() });
    fireEvent.click(screen.getByRole("button", { name: "Jaribu tena" }));

    expect(await lines("Siku zenye mauzo")).toHaveLength(2);
  });
});

describe("the year of a row", () => {
  it("is said among chosen dates of another year, whose heading alone can't tell the rows apart", async () => {
    theTotalsAre({
      "first=2025-12-20&last=2026-01-10&by=day": decemberTotals({
        rows: [
          { date: "2026-01-05", count: 1, total: "1000.00" },
          { date: "2025-12-24", count: 1, total: "2000.00" },
        ],
      }),
    });
    open("/sales/?first=2025-12-20&last=2026-01-10");
    render(<OnItsPage />);

    expect(await lines("Siku zenye mauzo")).toEqual([
      "Jumatatu 05/01 mauzo 1 1,000",
      "Jumatano 24/12/2025 mauzo 1 2,000",
    ]);
  });
});

describe("in English", () => {
  it("names the kinds, the month and its rows", async () => {
    setLanguage("en");
    open("/sales/?month=2026-12");
    render(<OnItsPage />);

    expect((await lines("Days with sales"))[0]).toBe(
      "Wednesday 23/12 5 sales 281,500",
    );
    const heading = await screen.findByRole("heading", { level: 2 });
    fireEvent.click(within(heading).getByRole("button"));
    const sheet = await screen.findByRole("dialog", { name: "Show sales for" });
    expect(
      within(sheet)
        .getAllByRole("radio")
        .map((radio) => wordsOf(radio.closest("label"))),
    ).toEqual(["A day", "A month", "A year", "Dates"]);
  });
});
