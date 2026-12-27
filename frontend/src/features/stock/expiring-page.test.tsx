// expiring-page.test.tsx — what expires soon says each lot, its side and its date, as the server orders them (STK-11).
//
//     a line       Ivermectin 1% 50 ml · chupa 8 · bechi IVM-014 · Dawa · inaisha 18/01/2027 · siku 25 zimebaki
//     expired      muda umeisha tangu 17/12/2026, in red, with no days left to count
//     a tap        the product's own page on Mzigo
//     none near    said in words; and past 100, how many of how many
//     left open    asked again every minute, the lines kept under the reason when that fails
import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ASK_AGAIN_EVERY } from "@/api/ask-again";
import { setLanguage } from "@/i18n/language";
import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import { router } from "@/test/router";
import { EXPIRING_ROUTE, expiringAnswer, expiringLot } from "@/test/stock";

import { ExpiringScreen } from "./expiring-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const BABA = whoIsHere([
  { side: DAWA, permissions: ["report.view"] },
  { side: VYAKULA, permissions: ["report.view"] },
]);
const TITLE = "Zinazokaribia kuisha muda";
const NONE = "Hakuna bechi inayokaribia kuisha muda.";

const EXPIRED = expiringLot({
  name: "Albendazole 2.5% 1 L",
  lot_number: "ALB-002",
  expiry_date: "2026-12-17",
  days_left: -7,
  quantity: "3.000",
  units: [
    {
      factor: "1.000",
      word_one: "chupa",
      word_many: "chupa",
      is_weighed: false,
      is_default: true,
    },
  ],
});

/** The server answers these, and Baba opens the page. */
function show(body = expiringAnswer([])) {
  answer("GET", ME, { status: 200, body: BABA });
  answer("GET", EXPIRING_ROUTE, { status: 200, body });
  return render(<ExpiringScreen />);
}

async function lines(): Promise<string[]> {
  return within(await screen.findByRole("list", { name: TITLE }))
    .getAllByRole("listitem")
    .map((line) => line.textContent ?? "");
}

describe("what expires soon", () => {
  it("says each lot, its side, its date and the days left, in the server's order", async () => {
    show(
      expiringAnswer([
        EXPIRED,
        expiringLot(),
        expiringLot({
          name: "Chumvi ya madini",
          side: VYAKULA.name,
          lot_number: "CHM-9",
          expiry_date: "2027-03-14",
          days_left: 80,
          quantity: "26.000",
          base_unit: "kg",
          units: [],
        }),
      ]),
    );

    expect(await lines()).toEqual([
      "Albendazole 2.5% 1 L chupa 3 bechi ALB-002 · Dawa muda umeisha tangu 17/12/2026",
      "Ivermectin 1% 50 ml chupa 8 bechi IVM-014 · Dawa inaisha 18/01/2027 · siku 25 zimebaki",
      "Chumvi ya madini kilo 26 bechi CHM-9 · Vyakula inaisha 14/03/2027 · siku 80 zimebaki",
    ]);
  });

  it("writes an expired lot's date in red, and no other's", async () => {
    show(expiringAnswer([EXPIRED, expiringLot()]));

    // The words say it too, for someone who doesn't see the colour.
    const gone = await screen.findByText(/muda umeisha/);
    expect(gone.className).toContain("text-destructive");
    expect(screen.getByText(/siku 25/).className).not.toContain("destructive");
  });

  it("says the last days as people do: one day, and today", async () => {
    // A lot is good on the day printed on its box, so on that day it has not expired, and nothing is left to count.
    show(
      expiringAnswer([
        expiringLot({ expiry_date: "2026-12-24", days_left: 0 }),
        expiringLot({ expiry_date: "2026-12-25", days_left: 1 }),
      ]),
    );

    const [today, tomorrow] = await lines();
    expect(today).toMatch(/inaisha leo$/);
    expect(tomorrow).toMatch(/inaisha 25\/12\/2026 · siku 1 imebaki$/);
  });

  it("opens the product's own page on Mzigo from its line", async () => {
    show(expiringAnswer([expiringLot({ product: "p-1" })]));

    expect(
      (
        await screen.findByRole("link", { name: "Ivermectin 1% 50 ml" })
      ).getAttribute("href"),
      // Next.js's link adds the slash before the ? only in the built app (trailingSlash).
    ).toBe("/stock/view?id=p-1");
  });

  it("says so when none is near", async () => {
    show();

    expect(await screen.findByText(NONE)).toBeTruthy();
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("says how many of how many when the server has more than it shows", async () => {
    show(expiringAnswer([expiringLot(), expiringLot()], { count: 1300 }));

    expect(await screen.findByText("2 za kwanza kati ya 1,300")).toBeTruthy();
  });

  it("says no such thing when it shows them all", async () => {
    show(expiringAnswer([expiringLot()]));

    await lines();
    expect(screen.queryByText(/za kwanza/)).toBeNull();
  });

  it("speaks English to someone who chose it", async () => {
    setLanguage("en");
    show(
      expiringAnswer([
        EXPIRED,
        expiringLot({ expiry_date: "2026-12-25", days_left: 1 }),
      ]),
    );

    expect(
      (await screen.findAllByRole("listitem")).map((line) => line.textContent),
    ).toEqual([
      expect.stringMatching(/batch ALB-002 · Dawa expired on 17\/12\/2026$/),
      expect.stringMatching(/expires 25\/12\/2026 · 1 day left$/),
    ]);
  });
});

describe("who opens it, and from where", () => {
  it("tells someone who works on no side so, and asks for nothing", async () => {
    answer("GET", ME, { status: 200, body: whoIsHere([]) });

    render(<ExpiringScreen />);

    expect(await screen.findByText("Huna ruhusa ya kuona mzigo.")).toBeTruthy();
    expect(sent.map((request) => new URL(request.url).pathname)).toEqual([ME]);
  });

  it("leads from a fresh tab back to Mzigo", async () => {
    const history = vi
      .spyOn(window.history, "length", "get")
      .mockReturnValue(1);
    show();
    await screen.findByText(NONE);

    fireEvent.click(screen.getByRole("button", { name: "Rudi ulipotoka" }));

    expect(router.push).toHaveBeenCalledWith("/stock/");
    history.mockRestore();
  });
});

describe("a page left open", () => {
  beforeEach(() => {
    // The intervals too: the page asks again by one.
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const aMinutePasses = () =>
    act(() => vi.advanceTimersByTimeAsync(ASK_AGAIN_EVERY));

  it("lets a lot go within the minute of its last bottle leaving the shelf", async () => {
    show(expiringAnswer([EXPIRED, expiringLot()]));
    expect(await lines()).toHaveLength(2);

    answer("GET", EXPIRING_ROUTE, {
      status: 200,
      body: expiringAnswer([expiringLot()]),
    });
    await aMinutePasses();

    await vi.waitFor(async () => expect(await lines()).toHaveLength(1));
  });

  it("keeps the lines, with the reason above them, when a later answer fails", async () => {
    show(expiringAnswer([expiringLot()]));
    await lines();

    answer("GET", EXPIRING_ROUTE, refusal(429, "throttled"));
    await aMinutePasses();

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(await lines()).toHaveLength(1);
  });

  it("never says that none is near when it could not ask", async () => {
    answer("GET", ME, { status: 200, body: BABA });
    answer("GET", EXPIRING_ROUTE, refusal(404, "not_found"));

    render(<ExpiringScreen />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText(NONE)).toBeNull();
  });
});
