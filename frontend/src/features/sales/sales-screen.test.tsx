// sales-screen.test.tsx — Mauzo (SALE-17): the page opens on the shop's today with the day's total, each side's, and its
// sales, newest first; ‹ › move it a day, kept in the address; and nothing of it shows to someone who may not see it.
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
import { DAWA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import {
  dayTotals,
  LAPTOPS_ROUTE,
  nothingSold,
  saleRow,
  SALES_ROUTE,
  salesPage,
  type SaleTotals,
  SEES_SALES,
  TODAY,
  TOTALS_ROUTE,
} from "@/test/sales";

import { SalesScreen } from "./sales-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";

beforeEach(() => {
  window.history.replaceState(null, "", "/sales/");
  vi.useFakeTimers({ toFake: ["Date"] });
  // Wednesday 23 December, 18:00 in Arusha.
  vi.setSystemTime(new Date("2026-12-23T15:00:00Z"));
});

afterEach(() => {
  vi.useRealTimers();
});

/** Mauzo on its page: handed what the address asks for, and again each time it changes, as page.tsx does. */
function OnItsPage() {
  return <SalesScreen asked={useTestAddress()} />;
}

type Day = { totals: SaleTotals; sales: ReturnType<typeof salesPage> };

/** The owner is logged in; each day answers with its own totals and sales, or as a day nobody sold. */
function theShopSold(days: Record<string, Day>) {
  answer("GET", ME, { status: 200, body: SEES_SALES });
  answer("GET", TOTALS_ROUTE, (request) => {
    const day = new URL(request.url).searchParams.get("first") ?? "";
    return Response.json(days[day]?.totals ?? nothingSold(day));
  });
  answer("GET", SALES_ROUTE, (request) => {
    const day = new URL(request.url).searchParams.get("day") ?? "";
    return Response.json(days[day]?.sales ?? salesPage([]));
  });
  // No laptop to tell of: last-sent.test.tsx is about them.
  answer("GET", LAPTOPS_ROUTE, { status: 200, body: [] });
}

/** What the page asked of one route, in order, each as its query. */
function asked(route: string): string[] {
  return sent
    .map((request) => new URL(request.url))
    .filter((url) => url.pathname === route)
    .map((url) => url.searchParams.toString());
}

/** A part's words, with the plain space people type for the one Intl writes after "TSh". */
function wordsOf(part: Element | null): string {
  return (part?.textContent ?? "").replace(/\u00a0/g, " ");
}

/** The lines of a list, by its name, each as its words. */
async function lines(name: string): Promise<string[]> {
  return within(await screen.findByRole("list", { name }))
    .getAllByRole("listitem")
    .map(wordsOf);
}

const theDay = () => screen.findByRole("heading", { level: 2 });
const before = () => screen.getByRole("button", { name: "Siku iliyotangulia" });
const after = () => screen.getByRole("button", { name: "Siku inayofuata" });

const WEDNESDAY: Day = {
  totals: dayTotals(TODAY),
  sales: salesPage([
    saleRow(),
    saleRow({
      made_at: "2026-12-23T08:40:00Z",
      by: "Baraka",
      side: "Vyakula",
      total: "140000.00",
      lines: [
        {
          product: "Layers mash",
          quantity: "2.000",
          word_one: "mfuko",
          word_many: "mifuko",
        },
      ],
    }),
  ]),
};

describe("today's sales", () => {
  it("opens on today: the total, each side's with how many sales, and the sales as the server orders them", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });

    render(<OnItsPage />);

    expect(wordsOf(await theDay())).toBe("Leo, Jumatano 23/12");
    expect(await lines("Jumla ya kila upande")).toEqual([
      "Dawa mauzo 3 TSh 66,500",
      "Vyakula mauzo 2 TSh 215,000",
    ]);
    expect(wordsOf(screen.getByText("Jumla").parentElement)).toBe(
      "Jumla TSh 281,500",
    );
    // One is "kipande 1", three are "vipande 3": Swahili changes the word (CAT-2).
    expect(await lines("Mauzo ya siku hii")).toEqual([
      "12:03 Asha · Dawa 5,500 Sindano 5 ml, vipande 3 Sabuni ya mbwa, kipande 1",
      "11:40 Baraka · Vyakula 140,000 Layers mash, mifuko 2",
    ]);
    expect(asked(TOTALS_ROUTE)).toEqual([
      "first=2026-12-23&last=2026-12-23&by=day",
    ]);
    expect(asked(SALES_ROUTE)).toEqual(["day=2026-12-23"]);
  });

  it("opens a sale's own page from its line, named by its time, its seller and its sum", async () => {
    const [ashas] = WEDNESDAY.sales.results;
    theShopSold({ [TODAY]: WEDNESDAY });

    render(<OnItsPage />);

    // Asha may sell twenty times a day: by her name alone, a screen reader's list of links would say one thing twenty
    // times.
    const link = await screen.findByRole("link", {
      name: "12:03 Asha · Dawa 5,500",
    });
    expect(link.getAttribute("href")).toMatch(
      new RegExp(`^/sales/view/?\\?id=${ashas!.id}$`),
    );
  });

  it("takes today from the shop's calendar, not from the world's", async () => {
    // 00:30 on Thursday in Arusha, Wednesday still in UTC.
    vi.setSystemTime(new Date("2026-12-23T21:30:00Z"));
    theShopSold({
      "2026-12-24": {
        totals: dayTotals("2026-12-24", { today: "2026-12-24" }),
        sales: salesPage([saleRow({ made_at: "2026-12-23T21:10:00Z" })]),
      },
    });

    render(<OnItsPage />);

    expect(wordsOf(await theDay())).toBe("Leo, Alhamisi 24/12");
    // Its time too, on the shop's clock.
    expect((await lines("Mauzo ya siku hii"))[0]).toMatch(/^00:10 Asha/);
  });

  it("believes the server's today over a phone whose date is a day ahead", async () => {
    vi.setSystemTime(new Date("2026-12-24T15:00:00Z"));
    theShopSold({ [TODAY]: WEDNESDAY });

    render(<OnItsPage />);

    await screen.findByRole("list", { name: "Mauzo ya siku hii" });
    expect(wordsOf(await theDay())).toBe("Leo, Jumatano 23/12");
    expect(after().getAttribute("aria-disabled")).toBe("true");
  });

  it("opens on the server's today on a phone whose date is a day behind", async () => {
    vi.setSystemTime(new Date("2026-12-22T15:00:00Z"));
    theShopSold({ [TODAY]: WEDNESDAY });

    render(<OnItsPage />);

    // Tuesday, by the phone, until the server says it is Wednesday.
    await waitFor(async () =>
      expect(wordsOf(await theDay())).toBe("Leo, Jumatano 23/12"),
    );
    expect(await lines("Mauzo ya siku hii")).toHaveLength(2);

    fireEvent.click(before());

    expect(wordsOf(await theDay())).toBe("Jumanne 22/12");
  });

  it("says so when nobody sold, with each side still there at 0", async () => {
    theShopSold({});

    render(<OnItsPage />);

    expect(await screen.findByText("Hakuna mauzo siku hii.")).toBeTruthy();
    expect(await lines("Jumla ya kila upande")).toEqual([
      "Dawa mauzo 0 TSh 0",
      "Vyakula mauzo 0 TSh 0",
    ]);
    expect(
      screen.queryByRole("list", { name: "Mauzo ya siku hii" }),
    ).toBeNull();
  });

  it("speaks English to someone who chose it", async () => {
    setLanguage("en");
    theShopSold({ [TODAY]: WEDNESDAY });

    render(<OnItsPage />);

    expect(wordsOf(await theDay())).toBe("Today, Wednesday 23/12");
    expect((await lines("Each side's total"))[0]).toBe(
      "Dawa 3 sales TSh 66,500",
    );
    // The words of a product's sizes are the shop's own, from its catalog; English puts the number first.
    expect((await lines("This day's sales"))[1]).toBe(
      "11:40 Baraka · Vyakula 140,000 Layers mash, 2 mifuko",
    );
  });
});

describe("‹ ›", () => {
  it("goes back a day, asks for it, keeps it in the address, and comes back to today", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    render(<OnItsPage />);
    await screen.findByRole("list", { name: "Mauzo ya siku hii" });

    fireEvent.click(before());

    expect(await screen.findByText("Hakuna mauzo siku hii.")).toBeTruthy();
    // No "Leo": it is yesterday.
    expect(wordsOf(await theDay())).toBe("Jumanne 22/12");
    expect(window.location.search).toBe("?day=2026-12-22");
    expect(asked(SALES_ROUTE).at(-1)).toBe("day=2026-12-22");
    expect(asked(TOTALS_ROUTE).at(-1)).toBe(
      "first=2026-12-22&last=2026-12-22&by=day",
    );

    fireEvent.click(after());

    expect(wordsOf(await theDay())).toBe("Leo, Jumatano 23/12");
  });

  it("stops › at today", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    render(<OnItsPage />);
    await theDay();

    // Greyed out, and kept in the Tab order, as on the month pages (month-switch.tsx).
    expect(after().getAttribute("aria-disabled")).toBe("true");
    fireEvent.click(after());

    expect(wordsOf(await theDay())).toBe("Leo, Jumatano 23/12");
    expect(window.location.search).toBe("");
  });

  it("lets › reach the new day once midnight has passed on an open page", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    render(<OnItsPage />);
    await screen.findByRole("list", { name: "Mauzo ya siku hii" });

    // Baba unlocks his phone at 08:00 the next morning, with the page still open on Wednesday.
    vi.setSystemTime(new Date("2026-12-24T05:00:00Z"));
    theShopSold({
      [TODAY]: {
        ...WEDNESDAY,
        totals: dayTotals(TODAY, { today: "2026-12-24" }),
      },
    });
    act(() => {
      document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
      window.dispatchEvent(new Event("focus"));
    });

    // The page stays on the day he left, no longer called today.
    await waitFor(async () =>
      expect(wordsOf(await theDay())).toBe("Jumatano 23/12"),
    );
    expect(after().getAttribute("aria-disabled")).not.toBe("true");
  });
});

describe("the day in the address", () => {
  it("opens on it", async () => {
    window.history.replaceState(null, "", "/sales/?day=2026-12-21");
    theShopSold({});

    render(<OnItsPage />);

    expect(wordsOf(await theDay())).toBe("Jumatatu 21/12");
    expect(asked(SALES_ROUTE)).toEqual(["day=2026-12-21"]);
  });

  it("says the year of a day of another year", async () => {
    window.history.replaceState(null, "", "/sales/?day=2025-12-23");
    theShopSold({});

    render(<OnItsPage />);

    expect(wordsOf(await theDay())).toBe("Jumanne 23/12/2025");
  });

  it.each(["2026-12-24", "2026-02-31", "jana"])(
    "opens today for %s: a day to come, or none at all",
    async (day) => {
      window.history.replaceState(null, "", `/sales/?day=${day}`);
      theShopSold({ [TODAY]: WEDNESDAY });

      render(<OnItsPage />);

      expect(wordsOf(await theDay())).toBe("Leo, Jumatano 23/12");
      expect(asked(SALES_ROUTE)).toEqual(["day=2026-12-23"]);
    },
  );
});

describe("Onyesha zaidi", () => {
  /** Asha's sale, then Baraka's on a second page; or that page refused. */
  function twoPages({ refused = false } = {}) {
    theShopSold({ [TODAY]: WEDNESDAY });
    answer("GET", SALES_ROUTE, (request) => {
      if (!new URL(request.url).searchParams.has("cursor"))
        return Response.json(
          salesPage([saleRow()], {
            next: `http://shop.test${SALES_ROUTE}?cursor=cD0x&day=${TODAY}`,
          }),
        );
      return refused
        ? Response.json(refusal(404, "not_found").body, { status: 404 })
        : Response.json(salesPage([saleRow({ by: "Baraka" })]));
    });
  }

  it("brings the next sales after the first, moves to the first new one, and goes at the end", async () => {
    twoPages();
    render(<OnItsPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Onyesha zaidi" }),
    );

    await screen.findByText("Baraka · Dawa");
    const list = screen.getByRole("list", { name: "Mauzo ya siku hii" });
    const [asha, baraka] = within(list).getAllByRole("listitem");
    expect(wordsOf(asha!)).toContain("Asha");
    // The button that asked is gone, so the keyboard goes on from the first new sale, whose link Enter opens.
    await waitFor(() =>
      expect(document.activeElement).toBe(within(baraka!).getByRole("link")),
    );
    expect(screen.queryByRole("button", { name: "Onyesha zaidi" })).toBeNull();
    expect(asked(SALES_ROUTE).at(-1)).toBe("day=2026-12-23&cursor=cD0x");
  });

  it("keeps the sales already shown when the next ones fail, and says why under them", async () => {
    twoPages({ refused: true });
    render(<OnItsPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Onyesha zaidi" }),
    );

    const why = await screen.findByRole("alert");
    const list = screen.getByRole("list", { name: "Mauzo ya siku hii" });
    expect(
      list.compareDocumentPosition(why) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
    // The button is still there, to try again.
    expect(screen.getByRole("button", { name: "Onyesha zaidi" })).toBeTruthy();
  });
});

describe("when a read fails", () => {
  const FAILED = refusal(404, "not_found");

  it("shows the sales though the totals failed, and brings the totals once asked again", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    answer("GET", TOTALS_ROUTE, FAILED);
    render(<OnItsPage />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(await lines("Mauzo ya siku hii")).toHaveLength(2);

    theShopSold({ [TODAY]: WEDNESDAY });
    const again = screen.getByRole("button", { name: "Jaribu tena" });
    again.focus();
    fireEvent.click(again);
    // It stays until the answer comes: refused once more, it is there to press again.
    expect(document.activeElement).toBe(again);

    expect(await lines("Jumla ya kila upande")).toHaveLength(2);
    expect(screen.queryByRole("alert")).toBeNull();
    // It went with its reason, so the keyboard goes to the day, not to the top of the page.
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Leo, Jumatano 23/12" }),
    );
  });

  it("shows the totals though the sales failed, and never says that nobody sold", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    answer("GET", SALES_ROUTE, FAILED);
    render(<OnItsPage />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(await lines("Jumla ya kila upande")).toHaveLength(2);
    expect(screen.queryByText("Hakuna mauzo siku hii.")).toBeNull();

    theShopSold({ [TODAY]: WEDNESDAY });
    fireEvent.click(screen.getByRole("button", { name: "Jaribu tena" }));

    expect(await lines("Mauzo ya siku hii")).toHaveLength(2);
  });

  it("says it once when both failed, and one press asks for both again", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    answer("GET", TOTALS_ROUTE, FAILED);
    answer("GET", SALES_ROUTE, FAILED);
    render(<OnItsPage />);

    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(""),
    );
    expect(screen.getAllByRole("alert")).toHaveLength(1);

    theShopSold({ [TODAY]: WEDNESDAY });
    fireEvent.click(screen.getByRole("button", { name: "Jaribu tena" }));

    expect(await lines("Jumla ya kila upande")).toHaveLength(2);
    expect(await lines("Mauzo ya siku hii")).toHaveLength(2);
  });
});

describe("someone who may not see the sales", () => {
  it("is told so, and nothing is asked of the server for them", async () => {
    theShopSold({ [TODAY]: WEDNESDAY });
    // Asha sells at Dawa: she writes sales, and sees no report.
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([
        { side: DAWA, permissions: ["sale.write", "sale.take_payment"] },
      ]),
    });

    render(<OnItsPage />);

    expect(await screen.findByText("Huna ruhusa ya kuona mauzo.")).toBeTruthy();
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
    expect(asked(TOTALS_ROUTE)).toEqual([]);
    expect(asked(SALES_ROUTE)).toEqual([]);
    expect(asked(LAPTOPS_ROUTE)).toEqual([]);
  });

  it("opens to a manager of one side alone", async () => {
    theShopSold({
      [TODAY]: {
        totals: dayTotals(TODAY, {
          count: 3,
          total: "66500.00",
          sides: [{ id: DAWA.id, name: "Dawa", count: 3, total: "66500.00" }],
        }),
        sales: salesPage([saleRow()]),
      },
    });
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([{ side: DAWA, permissions: ["report.view"] }]),
    });

    render(<OnItsPage />);

    expect(await lines("Jumla ya kila upande")).toEqual([
      "Dawa mauzo 3 TSh 66,500",
    ]);
  });
});
