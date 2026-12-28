// stock-left-open.test.tsx — Mzigo says when each laptop of the open side last sent, as a sale still on one is not taken
// off the shelf's numbers yet; and left open, it asks for all of itself again every minute (STK-10). How the times are
// worded, and which laptops count, is Mauzo's last-sent.test.tsx's: the part is the same one.
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ASK_AGAIN_EVERY } from "@/api/ask-again";
import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import { laptop, LAPTOPS_ROUTE } from "@/test/sales";
import {
  EXPIRING_ROUTE,
  expiringAnswer,
  expiringLot,
  productStock,
  STOCK_ROUTE,
  stockAnswer,
  stockRouteOf,
  stockRow,
} from "@/test/stock";

import { ProductStockScreen } from "./product-stock-page";
import { StockScreen } from "./stock-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const LAPTOPS = "Kompyuta zimetuma lini";
const FAILED = refusal(404, "not_found");
const [DAWAS, VYAKULAS] = [
  laptop({ last_synced_at: "2026-12-24T09:05:00Z" }),
  laptop({
    name: "Laptop ya Vyakula",
    home_side: VYAKULA.id,
    last_synced_at: "2026-12-23T15:40:00Z",
  }),
];

beforeEach(() => {
  window.history.replaceState(null, "", "/stock/");
  // The intervals too: the page asks again by one.
  vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
  // Thursday 24 December, 12:10 in Arusha: the day the made-up answers call today.
  vi.setSystemTime(new Date("2026-12-24T09:10:00Z"));
  answer("GET", "/api/auth/me/", {
    status: 200,
    body: whoIsHere([
      { side: DAWA, permissions: ["report.view"] },
      { side: VYAKULA, permissions: ["report.view"] },
    ]),
  });
  answer("GET", LAPTOPS_ROUTE, { status: 200, body: [DAWAS, VYAKULAS] });
  answer("GET", EXPIRING_ROUTE, { status: 200, body: expiringAnswer([]) });
  bottlesLeft("4.100");
});

afterEach(() => {
  vi.useRealTimers();
});

/** Amitraz alone on every shelf, so much of it left. */
function bottlesLeft(quantity: string) {
  answer("GET", STOCK_ROUTE, {
    status: 200,
    body: stockAnswer([stockRow({ quantity })]),
  });
}

const aMinutePasses = (minutes = 1) =>
  act(() => vi.advanceTimersByTimeAsync(minutes * ASK_AGAIN_EVERY));

const paths = () => sent.map((request) => new URL(request.url).pathname);
const times = (route: string) =>
  paths().filter((each) => each === route).length;

async function sentLines(): Promise<(string | null)[]> {
  return within(await screen.findByRole("list", { name: LAPTOPS }))
    .getAllByRole("listitem")
    .map((line) => line.textContent);
}

describe("when each laptop last sent", () => {
  it("says it of the open side's laptops alone", async () => {
    render(<StockScreen />);
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:05"]);

    fireEvent.click(screen.getByRole("tab", { name: "Vyakula" }));

    await waitFor(async () =>
      expect(await sentLines()).toEqual([
        "Laptop ya Vyakula: imetuma jana 18:40",
      ]),
    );
  });

  it("asks the times before the numbers, so the numbers hold all that was sent by then", async () => {
    render(<StockScreen />);
    await sentLines();
    await aMinutePasses();
    await waitFor(() => expect(times(STOCK_ROUTE)).toBe(2));

    expect(
      paths().filter((path) => path === LAPTOPS_ROUTE || path === STOCK_ROUTE),
    ).toEqual([LAPTOPS_ROUTE, STOCK_ROUTE, LAPTOPS_ROUTE, STOCK_ROUTE]);
  });

  it("doesn't ask the times again for each search, which would wait for them", async () => {
    render(<StockScreen />);
    await sentLines();

    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "amitraz" },
    });
    await waitFor(() => expect(times(STOCK_ROUTE)).toBe(2));

    // The times read a moment ago are older than the new numbers, never newer, so they still hold.
    expect(times(LAPTOPS_ROUTE)).toBe(1);
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:05"]);
  });

  it("says so when the server can't tell, with the numbers still there and no alarm", async () => {
    answer("GET", LAPTOPS_ROUTE, FAILED);

    render(<StockScreen />);

    expect(
      await screen.findByText("Haijulikani kompyuta zimetuma lini."),
    ).toBeTruthy();
    expect(screen.getByText("chupa 41")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says nothing of the laptops where there is no number to explain", async () => {
    answer("GET", STOCK_ROUTE, { status: 200, body: stockAnswer([]) });

    render(<StockScreen />);

    await screen.findByText("Bado hakuna bidhaa upande huu.");
    expect(screen.queryByRole("list", { name: LAPTOPS })).toBeNull();
  });
});

describe("a page left open", () => {
  it("shows a sale within the minute of its laptop sending it", async () => {
    render(<StockScreen />);
    expect(await screen.findByText("chupa 41")).toBeTruthy();

    // Asha sold one at 12:08, and her laptop has just sent it.
    answer("GET", LAPTOPS_ROUTE, {
      status: 200,
      body: [laptop({ last_synced_at: "2026-12-24T09:11:00Z" })],
    });
    bottlesLeft("4.000");
    await aMinutePasses();

    expect(await screen.findByText("chupa 40")).toBeTruthy();
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:11"]);
  });

  it("counts again what expires soon, with the shelf", async () => {
    render(<StockScreen />);
    expect(
      await screen.findByRole("link", {
        name: "Zinazokaribia kuisha muda: 0",
      }),
    ).toBeTruthy();

    answer("GET", EXPIRING_ROUTE, {
      status: 200,
      body: expiringAnswer([expiringLot()]),
    });
    await aMinutePasses();

    expect(
      await screen.findByRole("link", {
        name: "Zinazokaribia kuisha muda: 1",
      }),
    ).toBeTruthy();
  });

  it("keeps the last number of what expires soon when a later minute's question fails", async () => {
    // The last answer is still the best one known, as the list itself keeps its lines: no number would say that nobody
    // looked, and 0 that nothing expires.
    answer("GET", EXPIRING_ROUTE, {
      status: 200,
      body: expiringAnswer([expiringLot()]),
    });
    render(<StockScreen />);
    const button = { name: /^Zinazokaribia kuisha muda/ };
    await waitFor(() =>
      expect(screen.getByRole("link", button).textContent).toMatch(/: 1$/),
    );

    answer("GET", EXPIRING_ROUTE, FAILED);
    await aMinutePasses();
    await waitFor(() => expect(times(EXPIRING_ROUTE)).toBe(2));
    // A second minute, so the first one's refusal has surely reached the page.
    await aMinutePasses();
    await waitFor(() => expect(times(EXPIRING_ROUTE)).toBe(3));

    expect(screen.getByRole("link", button).textContent).toMatch(/: 1$/);
  });

  it("keeps one product's own page true too", async () => {
    const one = productStock();
    answer("GET", stockRouteOf(one.id), { status: 200, body: one });
    render(<ProductStockScreen id={one.id} />);
    expect(await screen.findByText("chupa 28")).toBeTruthy();

    const [side] = one.sides;
    answer("GET", stockRouteOf(one.id), {
      status: 200,
      body: { ...one, sides: [{ ...side, quantity: "1.350" }] },
    });
    await aMinutePasses();

    expect(await screen.findByText("chupa 27")).toBeTruthy();
  });

  it("takes one product's numbers away once the server says there is no such product", async () => {
    // Its last bottles sold after it was stopped: "chupa 28" under "Hakijapatikana" would say both at once.
    const one = productStock();
    answer("GET", stockRouteOf(one.id), { status: 200, body: one });
    render(<ProductStockScreen id={one.id} />);
    expect(await screen.findByText("chupa 28")).toBeTruthy();

    // Any other failure says nothing of the bottles, so they stay.
    answer("GET", stockRouteOf(one.id), refusal(429, "throttled"));
    await aMinutePasses();
    await screen.findByRole("alert");
    expect(screen.getByText("chupa 28")).toBeTruthy();

    answer("GET", stockRouteOf(one.id), FAILED);
    await aMinutePasses();
    expect(await screen.findByText(/Hakijapatikana/)).toBeTruthy();
    expect(screen.queryByText("chupa 28")).toBeNull();
    expect(
      screen.getByRole("heading", { level: 1, name: "Mzigo" }),
    ).toBeTruthy();
  });

  it("keeps the last numbers, with the reason above them, when a later answer fails", async () => {
    render(<StockScreen />);
    await screen.findByText("chupa 41");

    answer("GET", STOCK_ROUTE, FAILED);
    await aMinutePasses();

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText("chupa 41")).toBeTruthy();
    expect(await sentLines()).toEqual(["Laptop ya Dawa: imetuma 12:05"]);
  });

  it("keeps the reason on show while numbers that never came are asked again", async () => {
    answer("GET", STOCK_ROUTE, FAILED);
    render(<StockScreen />);
    await screen.findByRole("alert");

    // Asked, and not yet answered: gone here and back a moment later, it would blink every minute.
    answer("GET", STOCK_ROUTE, () => new Promise<Response>(() => undefined));
    await aMinutePasses();
    await waitFor(() => expect(times(STOCK_ROUTE)).toBe(2));

    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.queryByText("Subiri kidogo…")).toBeNull();
  });

  it("keeps the lines still, under the reason, while a page that never came is asked again", async () => {
    answer("GET", STOCK_ROUTE, {
      status: 200,
      body: stockAnswer([stockRow()], { count: 21, pages: 2 }),
    });
    render(<StockScreen />);
    await screen.findByText("chupa 41");
    answer("GET", STOCK_ROUTE, FAILED);
    fireEvent.click(screen.getByRole("button", { name: "Ukurasa unaofuata" }));
    await screen.findByRole("alert");

    answer("GET", STOCK_ROUTE, () => new Promise<Response>(() => undefined));
    await aMinutePasses();
    await waitFor(() => expect(times(STOCK_ROUTE)).toBe(3));

    // Nobody pressed anything, so nothing on the page moves.
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.getByText("chupa 41")).toBeTruthy();
    expect(screen.getByText("1–1 kati ya 21")).toBeTruthy();
    expect(screen.queryByText("Subiri kidogo…")).toBeNull();
  });

  it("never brings one search's lines back under another's reason", async () => {
    render(<StockScreen />);
    await screen.findByText("chupa 41");
    answer("GET", STOCK_ROUTE, FAILED);
    fireEvent.change(screen.getByRole("searchbox"), {
      target: { value: "pumba" },
    });
    await screen.findByRole("alert");

    // The store would show the last answer again for as long as this one takes: Amitraz, for "pumba".
    answer("GET", STOCK_ROUTE, () => new Promise<Response>(() => undefined));
    await aMinutePasses();
    await waitFor(() => expect(times(STOCK_ROUTE)).toBe(3));

    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.queryByText("chupa 41")).toBeNull();
    expect(screen.queryByText("Inatafuta…")).toBeNull();
  });
});
