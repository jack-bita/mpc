// sales-left-open.test.tsx — Mauzo left open on today (SALE-17), as it asks for all of itself again every minute: what
// the person is reading, and where the keyboard stands, stay put; and the page notices midnight by itself. What it says
// of the laptops is last-sent.test.tsx's.
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ASK_AGAIN_EVERY } from "@/features/devices/device-health";
import { useTestAddress } from "@/test/address";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import {
  dayTotals,
  laptop,
  LAPTOPS_ROUTE,
  type SaleRow,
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

const FAILED = refusal(404, "not_found");
const LIST = "Mauzo ya siku hii";

beforeEach(() => {
  window.history.replaceState(null, "", "/sales/");
  // The intervals too: the page asks again by one.
  vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
  // Wednesday 23 December, 18:00 in Arusha.
  vi.setSystemTime(new Date("2026-12-23T15:00:00Z"));
  answer("GET", "/api/auth/me/", { status: 200, body: SEES_SALES });
  answer("GET", TOTALS_ROUTE, { status: 200, body: dayTotals(TODAY) });
  answer("GET", SALES_ROUTE, { status: 200, body: salesPage([saleRow()]) });
  answer("GET", LAPTOPS_ROUTE, { status: 200, body: [laptop()] });
});

afterEach(() => {
  vi.useRealTimers();
});

/** Mauzo on its page: handed what the address asks for, and again each time it changes, as page.tsx does. */
function OnItsPage() {
  return <SalesScreen asked={useTestAddress()} />;
}

const aMinutePasses = () =>
  act(() => vi.advanceTimersByTimeAsync(ASK_AGAIN_EVERY));

/** How many times the page asked one route. */
const times = (route: string) =>
  sent.filter((request) => new URL(request.url).pathname === route).length;

/** A route that answers nothing until told to: the moment between the asking and the answer. */
function answersLater(route: string, body: unknown, status = 200) {
  let now = () => {};
  answer(
    "GET",
    route,
    () =>
      new Promise<Response>((done) => {
        now = () => done(Response.json(body, { status }));
      }),
  );
  return () => act(async () => now());
}

describe("a reason on show", () => {
  it("stays, with the keyboard on its button, while a total that never came is asked again", async () => {
    answer("GET", TOTALS_ROUTE, FAILED);
    render(<OnItsPage />);
    const again = await screen.findByRole("button", { name: "Jaribu tena" });
    again.focus();

    const refuse = answersLater(TOTALS_ROUTE, FAILED.body, 404);
    await aMinutePasses();
    await waitFor(() => expect(times(TOTALS_ROUTE)).toBe(2));

    // Asked, and not yet answered: gone here and back a moment later, it would blink every minute.
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(document.activeElement).toBe(again);
    expect(screen.getByRole("status").textContent).toBe("");
    await refuse();
    expect(document.activeElement).toBe(again);

    // The next minute's total comes: the button goes, and the keyboard goes to the day, not to the page's top.
    answer("GET", TOTALS_ROUTE, { status: 200, body: dayTotals(TODAY) });
    await aMinutePasses();
    expect(await screen.findByText(/281,500/)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Leo, Jumatano 23/12" }),
    );
  });

  it("stays under the sales when it was Onyesha zaidi's, though all is asked again", async () => {
    const first = salesPage([saleRow()], {
      next: `http://shop.test${SALES_ROUTE}?cursor=cD0x&day=${TODAY}`,
    });
    answer("GET", SALES_ROUTE, (request) =>
      new URL(request.url).searchParams.has("cursor")
        ? Response.json(FAILED.body, { status: 404 })
        : Response.json(first),
    );
    render(<OnItsPage />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Onyesha zaidi" }),
    );
    await screen.findByRole("alert");

    const bring = answersLater(SALES_ROUTE, first);
    await aMinutePasses();
    await waitFor(() => expect(times(SALES_ROUTE)).toBe(3));

    // Still beside its button, and no second one, over the sales, as if they had failed.
    const why = screen.getByRole("alert");
    expect(
      screen.getByRole("list", { name: LIST }).compareDocumentPosition(why) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Jaribu tena" })).toBeNull();
    await bring();
  });

  it("is of its own day: another day, still on its way, doesn't wear it", async () => {
    answer("GET", TOTALS_ROUTE, FAILED);
    render(<OnItsPage />);
    await screen.findByRole("alert");

    const bring = answersLater(
      TOTALS_ROUTE,
      dayTotals("2026-12-22", { total: "9000.00" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Siku iliyotangulia" }));

    await screen.findByRole("button", { name: "Jumanne 22/12" });
    expect(screen.queryByRole("alert")).toBeNull();
    await waitFor(() => expect(times(TOTALS_ROUTE)).toBe(2));
    await bring();
    expect(await screen.findByText(/9,000/)).toBeTruthy();
  });

  it("says that it is being asked again once Jaribu tena is pressed", async () => {
    answer("GET", TOTALS_ROUTE, FAILED);
    render(<OnItsPage />);
    const again = await screen.findByRole("button", { name: "Jaribu tena" });

    const refuse = answersLater(TOTALS_ROUTE, FAILED.body, 404);
    fireEvent.click(again);

    await waitFor(() =>
      expect(screen.getByRole("status").textContent).not.toBe(""),
    );
    await waitFor(() => expect(times(TOTALS_ROUTE)).toBe(2));
    await refuse();
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(""),
    );
  });
});

describe("the keyboard on a sale", () => {
  it("goes to the last sale on show when a new one pushes its own off the list", async () => {
    const [asha, baraka, neema] = [
      saleRow(),
      saleRow({ by: "Baraka" }),
      saleRow({ by: "Neema" }),
    ];
    const showing = (...rows: SaleRow[]) =>
      answer("GET", SALES_ROUTE, {
        status: 200,
        body: salesPage(rows, {
          next: `http://shop.test${SALES_ROUTE}?cursor=cD0x&day=${TODAY}`,
        }),
      });
    showing(baraka!, asha!);
    render(<OnItsPage />);
    const list = await screen.findByRole("list", { name: LIST });
    within(list).getAllByRole("link").at(-1)!.focus();

    // The server answers so many at a time: Neema's new sale leaves Asha's, the oldest, for Onyesha zaidi.
    showing(neema!, baraka!);
    await aMinutePasses();

    await screen.findByText("Neema · Dawa");
    expect(screen.queryByText("Asha · Dawa")).toBeNull();
    await waitFor(() =>
      expect(document.activeElement).toBe(
        within(list).getAllByRole("link").at(-1),
      ),
    );
  });

  it("stays where the person took it, though the sale it stood on before goes", async () => {
    const asha = saleRow();
    answer("GET", SALES_ROUTE, { status: 200, body: salesPage([asha]) });
    render(<OnItsPage />);
    (await screen.findByRole("link", { name: /Asha/ })).focus();
    const day = screen.getByRole("button", { name: "Leo, Jumatano 23/12" });
    day.focus();

    answer("GET", SALES_ROUTE, {
      status: 200,
      body: salesPage([saleRow({ by: "Neema" })]),
    });
    await aMinutePasses();

    await screen.findByText("Neema · Dawa");
    expect(document.activeElement).toBe(day);
  });

  it("stays on its sale when a new one only moves it down, and nowhere when it stood nowhere", async () => {
    const asha = saleRow();
    answer("GET", SALES_ROUTE, { status: 200, body: salesPage([asha]) });
    render(<OnItsPage />);
    const ashas = await screen.findByRole("link", { name: /Asha/ });

    answer("GET", SALES_ROUTE, {
      status: 200,
      body: salesPage([saleRow({ by: "Baraka" }), asha]),
    });
    await aMinutePasses();
    await screen.findByText("Baraka · Dawa");
    expect(document.activeElement).toBe(document.body);

    ashas.focus();
    answer("GET", SALES_ROUTE, {
      status: 200,
      body: salesPage([saleRow({ by: "Neema" }), asha]),
    });
    await aMinutePasses();
    await screen.findByText("Neema · Dawa");
    expect(document.activeElement).toBe(ashas);
  });
});

describe("Onyesha zaidi, still on its way as the minute passes", () => {
  it("brings its sales all the same", async () => {
    answer("GET", SALES_ROUTE, {
      status: 200,
      body: salesPage([saleRow()], {
        next: `http://shop.test${SALES_ROUTE}?cursor=cD0x&day=${TODAY}`,
      }),
    });
    render(<OnItsPage />);
    const more = await screen.findByRole("button", { name: "Onyesha zaidi" });

    const bring = answersLater(
      SALES_ROUTE,
      salesPage([saleRow({ by: "Baraka" })]),
    );
    fireEvent.click(more);
    await waitFor(() => expect(times(SALES_ROUTE)).toBe(2));
    await aMinutePasses();
    await bring();

    expect(await screen.findByText("Baraka · Dawa")).toBeTruthy();
    expect(screen.getByText("Asha · Dawa")).toBeTruthy();
  });
});

describe("midnight", () => {
  it("is noticed by the page's own minute: the day stays, no longer called today, and › opens the new one", async () => {
    // 23:59:30 in Arusha.
    vi.setSystemTime(new Date("2026-12-23T20:59:30Z"));
    render(<OnItsPage />);
    expect(
      await screen.findByRole("list", { name: "Kompyuta zimetuma lini" }),
    ).toBeTruthy();

    answer("GET", TOTALS_ROUTE, {
      status: 200,
      body: dayTotals(TODAY, { today: "2026-12-24" }),
    });
    await aMinutePasses();

    expect(
      await screen.findByRole("button", { name: "Jumatano 23/12" }),
    ).toBeTruthy();
    expect(
      screen
        .getByRole("button", { name: "Siku inayofuata" })
        .getAttribute("aria-disabled"),
    ).not.toBe("true");
    // Over: nothing more is said of the laptops, and nothing asked by the clock.
    expect(
      screen.queryByRole("list", { name: "Kompyuta zimetuma lini" }),
    ).toBeNull();
    const askedSoFar = times(TOTALS_ROUTE);
    await aMinutePasses();
    expect(times(TOTALS_ROUTE)).toBe(askedSoFar);
  });
});
