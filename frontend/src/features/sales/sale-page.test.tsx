// sale-page.test.tsx — one sale's own page says when it was made, where and by whom, each thing sold with its price, the
// total, and how it was paid (SALE-17); and shows nothing to someone who may not see it.
import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { setLanguage } from "@/i18n/language";
import { DAWA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import { type Sale, saleRoute, SEES_SALES, wholeSale } from "@/test/sales";

import { SaleScreen } from "./sale-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  // Wednesday 23 December, 18:00 in Arusha.
  vi.setSystemTime(new Date("2026-12-23T15:00:00Z"));
});

afterEach(() => {
  vi.useRealTimers();
});

/** The page of `one`, as the owner sees it. */
function show(one: Sale) {
  answer("GET", ME, { status: 200, body: SEES_SALES });
  answer("GET", saleRoute(one.id), { status: 200, body: one });
  return render(<SaleScreen id={one.id} />);
}

/** A part's words, with the plain space people type for the one Intl writes after "TSh". */
function wordsOf(part: Element | null): string {
  return (part?.textContent ?? "").replace(/\u00a0/g, " ");
}

/** The sale's lines, each as its words. */
async function lines(name = "Vilivyouzwa"): Promise<string[]> {
  return within(await screen.findByRole("list", { name }))
    .getAllByRole("listitem")
    .map(wordsOf);
}

/** What a row says, by its name: "Jumla" → "TSh 5,500". */
function sum(name: string): string {
  return wordsOf(screen.getByText(name).nextElementSibling);
}

describe("one sale's page", () => {
  it("says when, where and who, each thing with its price, the total, and how it was paid", async () => {
    show(wholeSale());

    expect(
      await screen.findByRole("heading", { level: 1, name: "Mauzo D1-0014" }),
    ).toBeTruthy();
    expect(
      screen.getByText("Leo, Jumatano 23/12, saa 12:03 mchana"),
    ).toBeTruthy();
    expect(screen.getByText("Dawa")).toBeTruthy();
    expect(screen.getByText("Ameuza: Asha")).toBeTruthy();
    expect(await lines()).toEqual([
      "Sindano 5 ml · Kipande 3 × 500 1,500",
      "Sabuni ya mbwa · Kipande 1 × 4,000 4,000",
    ]);
    expect(sum("Jumla")).toBe("TSh 5,500");
    expect(sum("Taslimu")).toBe("TSh 5,500");
  });

  it("shows part of a unit, and a product sold in two units, a line each", async () => {
    show(
      wholeSale({
        total: "76250.00",
        lines: [
          {
            product: "Layers mash",
            unit: "Mfuko 50 kg",
            quantity: "1.000",
            unit_price: "70000.00",
            total: "70000.00",
          },
          {
            product: "Layers mash",
            unit: "Kilo",
            quantity: "2.500",
            unit_price: "2500.00",
            total: "6250.00",
          },
        ],
        payments: [{ method: "cash", amount: "76250.00" }],
      }),
    );

    expect(await lines()).toEqual([
      "Layers mash · Mfuko 50 kg 1 × 70,000 70,000",
      "Layers mash · Kilo 2.5 × 2,500 6,250",
    ]);
  });

  it("says each payment's own sum, not the sale's", async () => {
    show(
      wholeSale({
        payments: [
          { method: "cash", amount: "3000.00" },
          { method: "cash", amount: "2500.00" },
        ],
      }),
    );
    await lines();

    expect(
      screen
        .getAllByText("Taslimu")
        .map((paid) => wordsOf(paid.nextElementSibling)),
    ).toEqual(["TSh 3,000", "TSh 2,500"]);
  });

  it("says no Leo for another day's sale, and its year when that is another", async () => {
    const { unmount } = show(wholeSale({ made_at: "2026-12-22T17:10:00Z" }));
    expect(
      await screen.findByText("Jumanne 22/12, saa 20:10 usiku"),
    ).toBeTruthy();
    unmount();

    show(wholeSale({ made_at: "2025-12-23T05:10:00Z" }));
    expect(
      await screen.findByText("Jumanne 23/12/2025, saa 08:10 asubuhi"),
    ).toBeTruthy();
  });

  it("takes the day and the time from the shop's clock", async () => {
    // 00:10 on Wednesday in Arusha, Tuesday still in UTC.
    show(wholeSale({ made_at: "2026-12-22T21:10:00Z" }));

    expect(
      await screen.findByText("Leo, Jumatano 23/12, saa 00:10 usiku"),
    ).toBeTruthy();
  });

  it("speaks English to someone who chose it", async () => {
    setLanguage("en");
    show(wholeSale());

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sale D1-0014" }),
    ).toBeTruthy();
    expect(screen.getByText("Today, Wednesday 23/12, 12:03")).toBeTruthy();
    expect(screen.getByText("Sold by: Asha")).toBeTruthy();
    expect((await lines("What was sold"))[0]).toBe(
      "Sindano 5 ml · Kipande 3 × 500 1,500",
    );
    expect(sum("Total")).toBe("TSh 5,500");
    expect(sum("Cash")).toBe("TSh 5,500");
  });
});

describe("when there is no sale to show", () => {
  it("says a sale the server won't show was not found, under Mauzo's own title", async () => {
    const { id } = wholeSale();
    answer("GET", ME, { status: 200, body: SEES_SALES });
    answer("GET", saleRoute(id), refusal(404, "not_found"));

    render(<SaleScreen id={id} />);

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Hakijapatikana.",
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Mauzo" }),
    ).toBeTruthy();
    expect(screen.queryByText("Jumla")).toBeNull();
  });

  it("says so, and asks for no sale, when the address names none", async () => {
    answer("GET", ME, { status: 200, body: SEES_SALES });

    render(<SaleScreen id={null} />);

    expect(
      await screen.findByText("Hakuna mauzo yaliyochaguliwa."),
    ).toBeTruthy();
    // Nothing is on its way, so nothing says to wait once the person is known.
    await vi.waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(""),
    );
    expect(sent.map((request) => new URL(request.url).pathname)).toEqual([ME]);
  });

  it("tells someone who may see no sales so, and asks for none", async () => {
    // Asha sells: she holds no key to the reports.
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([{ side: DAWA, permissions: ["sale.write"] }]),
    });

    render(<SaleScreen id={wholeSale().id} />);

    expect(await screen.findByText("Huna ruhusa ya kuona mauzo.")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("");
    expect(sent.map((request) => new URL(request.url).pathname)).toEqual([ME]);
  });
});
