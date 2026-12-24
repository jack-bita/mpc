// last-sent.test.tsx — Mauzo says when each laptop last sent (SALE-17), as a sale still on one is in neither the list nor
// the total: on a period that holds today, for the working laptops of the sides whose sales the person sees; and the
// totals, the sales and those times are asked again on the same minute, so they always tell one story.
import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ASK_AGAIN_EVERY } from "@/features/devices/device-health";
import { setLanguage } from "@/i18n/language";
import { useTestAddress } from "@/test/address";
import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import {
  dayTotals,
  laptop,
  type Laptop,
  LAPTOPS_ROUTE,
  saleRow,
  SALES_ROUTE,
  salesPage,
  SEES_SALES,
  TODAY,
  TOTALS_ROUTE,
} from "@/test/sales";

import { SalesScreen } from "./sales-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const LIST = "Kompyuta zimetuma lini";

beforeEach(() => {
  open("/sales/");
  // The intervals too: the page asks again by one.
  vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
  // Wednesday 23 December, 18:00 in Arusha.
  vi.setSystemTime(new Date("2026-12-23T15:00:00Z"));
});

afterEach(() => {
  vi.useRealTimers();
});

function open(address: string) {
  window.history.replaceState(null, "", address);
}

/** Mauzo on its page: handed what the address asks for, and again each time it changes, as page.tsx does. */
function OnItsPage() {
  return <SalesScreen asked={useTestAddress()} />;
}

/** The owner's shop, which sold today, with these laptops. */
function theShopHas(...laptops: Laptop[]) {
  answer("GET", ME, { status: 200, body: SEES_SALES });
  answer("GET", TOTALS_ROUTE, { status: 200, body: dayTotals(TODAY) });
  answer("GET", SALES_ROUTE, { status: 200, body: salesPage([saleRow()]) });
  answer("GET", LAPTOPS_ROUTE, { status: 200, body: laptops });
}

/** The laptops' lines. */
async function sentLines(name = LIST): Promise<(string | null)[]> {
  return within(await screen.findByRole("list", { name }, { timeout: 3_000 }))
    .getAllByRole("listitem")
    .map((line) => line.textContent);
}

/** How many times the page asked one route. */
function times(route: string): number {
  return sent.filter((request) => new URL(request.url).pathname === route)
    .length;
}

describe("when each laptop last sent", () => {
  it("says the time today, yesterday with its word, an older day by its date, and one that never sent", async () => {
    theShopHas(
      laptop(),
      // 18:40 yesterday in Arusha.
      laptop({
        name: "Laptop ya Vyakula",
        home_side: VYAKULA.id,
        last_synced_at: "2026-12-22T15:40:00Z",
      }),
      laptop({
        name: "Simu ya akiba",
        last_synced_at: "2026-12-21T06:00:00Z",
      }),
      laptop({ name: "Laptop ya ghala", last_synced_at: null }),
    );

    render(<OnItsPage />);

    expect(await sentLines()).toEqual([
      "Laptop ya Dawa: imetuma 12:05",
      "Laptop ya Vyakula: imetuma jana 18:40",
      "Simu ya akiba: imetuma Jumatatu 21/12",
      "Laptop ya ghala: bado haijatuma",
    ]);
  });

  it("says how many records still wait on a laptop that sent only a part of them", async () => {
    // Dawa's laptop was offline all day, and sends what it holds a part at a time.
    theShopHas(
      laptop({ unsent_count: 3 }),
      laptop({ name: "Laptop ya pili", unsent_count: 1 }),
      laptop({ name: "Laptop ya tatu", unsent_count: 0 }),
      laptop({
        name: "Laptop ya ghala",
        last_synced_at: null,
        unsent_count: null,
      }),
    );

    render(<OnItsPage />);

    expect(await sentLines()).toEqual([
      "Laptop ya Dawa: imetuma 12:05 Kumbukumbu 3 zinasubiri kutumwa.",
      "Laptop ya pili: imetuma 12:05 Kumbukumbu 1 inasubiri kutumwa.",
      "Laptop ya tatu: imetuma 12:05",
      "Laptop ya ghala: bado haijatuma",
    ]);
  });

  it("takes its days from the shop's clock, not from the world's", async () => {
    // 00:10 on Wednesday in Arusha, Tuesday still in UTC; and 23:50 on Tuesday.
    theShopHas(
      laptop({ last_synced_at: "2026-12-22T21:10:00Z" }),
      laptop({
        name: "Laptop ya pili",
        last_synced_at: "2026-12-22T20:50:00Z",
      }),
    );

    render(<OnItsPage />);

    expect(await sentLines()).toEqual([
      "Laptop ya Dawa: imetuma 00:10",
      "Laptop ya pili: imetuma jana 23:50",
    ]);
  });

  it("leaves out a blocked laptop, and one of a side whose sales the person may not see", async () => {
    theShopHas(
      laptop(),
      laptop({ name: "Laptop iliyoibiwa", status: "blocked" }),
      laptop({ name: "Laptop ya Vyakula", home_side: VYAKULA.id }),
    );
    // She sells at Vyakula too, so the server names its laptop to her, but reads Dawa's reports alone.
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([
        { side: DAWA, permissions: ["report.view"] },
        { side: VYAKULA, permissions: ["sale.write"] },
      ]),
    });

    render(<OnItsPage />);

    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:05"]);
  });

  it("speaks English to someone who chose it", async () => {
    setLanguage("en");
    theShopHas(
      laptop(),
      laptop({ last_synced_at: "2026-12-22T15:40:00Z" }),
      laptop({ last_synced_at: "2026-12-21T06:00:00Z" }),
      laptop({ last_synced_at: null }),
    );

    render(<OnItsPage />);

    expect(await sentLines("When each laptop last sent")).toEqual([
      "Laptop ya Dawa: sent 12:05",
      "Laptop ya Dawa: sent yesterday 18:40",
      "Laptop ya Dawa: sent Monday 21/12",
      "Laptop ya Dawa: has not sent yet",
    ]);
  });
});

describe("the period on show", () => {
  it.each([
    "?month=2026-12",
    "?year=2026",
    "?first=2026-12-20&last=2026-12-23",
  ])("says it on %s, which holds today", async (address) => {
    open(`/sales/${address}`);
    theShopHas(laptop());

    render(<OnItsPage />);

    expect(await sentLines()).toHaveLength(1);
  });

  it.each([
    "?day=2026-12-22",
    "?month=2026-11",
    "?year=2025",
    "?first=2026-12-01&last=2026-12-22",
  ])("neither says it nor asks on %s, which is over", async (address) => {
    open(`/sales/${address}`);
    theShopHas(laptop());

    render(<OnItsPage />);
    await screen.findByRole("list", { name: "Jumla ya kila upande" });

    expect(screen.queryByRole("list", { name: LIST })).toBeNull();
    expect(times(LAPTOPS_ROUTE)).toBe(0);
  });

  it("takes the lines away as ‹ leaves today", async () => {
    theShopHas(laptop());
    render(<OnItsPage />);
    await sentLines();

    fireEvent.click(screen.getByRole("button", { name: "Siku iliyotangulia" }));

    expect(screen.queryByRole("list", { name: LIST })).toBeNull();
  });
});

describe("a page left open", () => {
  it("asks for the total, the sales and the laptops' times again on the same minute", async () => {
    theShopHas(laptop({ last_synced_at: "2026-12-23T08:58:00Z" }));
    render(<OnItsPage />);
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 11:58"]);
    await screen.findByText("Asha · Dawa");

    // The laptop's network came back, and it sent Baraka's sale: a new time over the old total would say that every sale
    // up to 12:06 is in it.
    theShopHas(laptop({ last_synced_at: "2026-12-23T09:06:00Z" }));
    answer("GET", TOTALS_ROUTE, {
      status: 200,
      body: dayTotals(TODAY, { count: 6, total: "290000.00" }),
    });
    answer("GET", SALES_ROUTE, {
      status: 200,
      body: salesPage([saleRow({ by: "Baraka" }), saleRow()]),
    });
    await act(() => vi.advanceTimersByTimeAsync(ASK_AGAIN_EVERY));

    expect(await screen.findByText(/290,000/)).toBeTruthy();
    expect(await screen.findByText("Baraka · Dawa")).toBeTruthy();
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:06"]);
  });

  it("asks nothing more for a period that is over", async () => {
    open("/sales/?day=2026-12-22");
    theShopHas(laptop());
    render(<OnItsPage />);
    await screen.findByText("Asha · Dawa");

    await act(() => vi.advanceTimersByTimeAsync(3 * ASK_AGAIN_EVERY));

    expect(times(TOTALS_ROUTE)).toBe(1);
    expect(times(SALES_ROUTE)).toBe(1);
    expect(times(LAPTOPS_ROUTE)).toBe(0);
  });
});

describe("when the laptops' times fail", () => {
  it("says so in their place, and still shows the total and the sales, with no alarm over them", async () => {
    theShopHas(laptop());
    answer("GET", LAPTOPS_ROUTE, refusal(404, "not_found"));

    render(<OnItsPage />);

    expect(
      await screen.findByText("Haijulikani kompyuta zimetuma lini."),
    ).toBeTruthy();
    expect(await screen.findByText(/281,500/)).toBeTruthy();
    expect(await screen.findByText("Asha · Dawa")).toBeTruthy();
    expect(screen.queryByRole("list", { name: LIST })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the times last read when a later answer fails", async () => {
    theShopHas(laptop());
    render(<OnItsPage />);
    await sentLines();

    answer("GET", LAPTOPS_ROUTE, refusal(404, "not_found"));
    await act(() => vi.advanceTimersByTimeAsync(ASK_AGAIN_EVERY));

    expect(times(LAPTOPS_ROUTE)).toBe(2);
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:05"]);
    expect(
      screen.queryByText("Haijulikani kompyuta zimetuma lini."),
    ).toBeNull();
  });

  it("says why once when the total failed, and no line stands under a total that never came", async () => {
    theShopHas(laptop());
    answer("GET", TOTALS_ROUTE, refusal(404, "not_found"));
    render(<OnItsPage />);
    await screen.findByText("Asha · Dawa");

    expect(await screen.findAllByRole("alert")).toHaveLength(1);
    expect(times(LAPTOPS_ROUTE)).toBe(1);
    expect(screen.queryByRole("list", { name: LIST })).toBeNull();
  });
});
