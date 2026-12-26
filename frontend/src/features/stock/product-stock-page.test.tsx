// product-stock-page.test.tsx — one product's page on Mzigo says what each side holds of it, its lots, and the total
// (STK-10).
//
//     a side       Dawa            chupa 28
//     its lots     IVM-014         chupa 8, inaisha 18/01/2027; in the server's order, the first to end on top
//     two sides    each with its own number and lots, then Jumla, the server's; no Jumla for one side
//     the link     Bei na taarifa zake, to the product's page on Bidhaa, only where Bidhaa opens it
import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { setLanguage } from "@/i18n/language";
import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import {
  lotLeft,
  type ProductStock,
  productStock,
  sideStock,
  stockRouteOf,
} from "@/test/stock";

import { ProductStockScreen } from "./product-stock-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const BABA = whoIsHere([
  { side: DAWA, permissions: ["report.view"] },
  { side: VYAKULA, permissions: ["report.view"] },
]);

/** The page of `one`, as Baba opens it. */
function show(one: ProductStock) {
  answer("GET", ME, { status: 200, body: BABA });
  answer("GET", stockRouteOf(one.id), { status: 200, body: one });
  return render(<ProductStockScreen id={one.id} />);
}

/** A list's own lines, without those of a list inside it: each side's lots are a list of their own. */
async function lines(name: string): Promise<string[]> {
  const list = await screen.findByRole("list", { name });
  return Array.from(list.children).map((line) => line.textContent ?? "");
}

const sides = () => lines("Kilichobaki kila upande");
const total = () => screen.queryByText("Jumla")?.parentElement?.textContent;

describe("one product's stock", () => {
  it("says what is left, and each lot with its date, in the server's order", async () => {
    show(
      productStock({
        sides: [
          sideStock({
            lots: [
              lotLeft(),
              lotLeft({
                lot_number: "IVM-021",
                expiry_date: "2028-01-28",
                quantity: "1.000",
              }),
            ],
          }),
        ],
      }),
    );

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Ivermectin 1% 50 ml",
      }),
    ).toBeTruthy();
    expect((await sides())[0]).toMatch(/^Dawa chupa 28/);
    expect(await lines("Bechi za Dawa")).toEqual([
      "IVM-014 chupa 8 inaisha 18/01/2027",
      "IVM-021 chupa 20 inaisha 28/01/2028",
    ]);
  });

  it("says in words that a lot's day is today, has gone by, or is not known", async () => {
    show(
      productStock({
        sides: [
          sideStock({
            lots: [
              lotLeft({ lot_number: "A1", expiry_date: "2026-12-23" }),
              lotLeft({ lot_number: "A2", expiry_date: "2026-12-24" }),
              lotLeft({ lot_number: "A3", expiry_date: null }),
            ],
          }),
        ],
      }),
    );

    expect(await lines("Bechi za Dawa")).toEqual([
      "A1 chupa 8 muda umeisha tangu 23/12/2026",
      "A2 chupa 8 inaisha leo",
      "A3 chupa 8 tarehe ya kuisha haijulikani",
    ]);
  });

  it("shows no lots for a product without any, and no total for one side", async () => {
    show(productStock());

    expect(await sides()).toEqual(["Dawa chupa 28"]);
    expect(screen.queryByText("Bechi")).toBeNull();
    // One side's number is the total already: twice the same number would look like two.
    expect(total()).toBeUndefined();
  });

  it("shows each side with its own lots, and the server's total under them", async () => {
    show(
      productStock({
        name: "Chumvi ya madini",
        base_unit: "pcs",
        units: [],
        sides: [
          sideStock({
            quantity: "36.000",
            lots: [lotLeft({ lot_number: "CH-1", quantity: "36.000" })],
          }),
          sideStock({
            id: VYAKULA.id,
            name: "Vyakula",
            quantity: "41.000",
            lots: [lotLeft({ lot_number: "CH-2", quantity: "41.000" })],
          }),
        ],
        // Not 77, which the lines would add up to: the page shows what the server says (ADR-0024).
        quantity: "78.000",
      }),
    );

    const [dawa, vyakula] = await sides();
    expect(dawa).toMatch(/^Dawa vipande 36/);
    expect(vyakula).toMatch(/^Vyakula vipande 41/);
    expect((await lines("Bechi za Dawa"))[0]).toMatch(/^CH-1 vipande 36/);
    expect((await lines("Bechi za Vyakula"))[0]).toMatch(/^CH-2 vipande 41/);
    expect(total()).toBe("Jumla vipande 78");
  });

  it("says Hakuna for a side with nothing left, and what a number below zero means", async () => {
    show(
      productStock({
        quantity: "-0.150",
        sides: [
          sideStock({ quantity: "0.000" }),
          sideStock({
            id: VYAKULA.id,
            name: "Vyakula",
            quantity: "-0.150",
            sold_here: false,
          }),
        ],
      }),
    );

    const [dawa, vyakula] = await sides();
    expect(dawa).toBe("Dawa Hakuna");
    expect(vyakula).toMatch(/^Vyakula [-−]\(chupa 3\)/);
    expect(vyakula).toContain("zimeuzwa zaidi ya mzigo ulioandikwa");
    expect(vyakula).toContain("haiuzwi tena");
  });

  it("says what a lot below zero means too", async () => {
    // Its side's number is above zero, so nothing else on the page would explain the minus.
    show(
      productStock({
        sides: [
          sideStock({
            lots: [
              lotLeft({ quantity: "-0.100" }),
              lotLeft({ lot_number: "IVM-021", quantity: "1.500" }),
            ],
          }),
        ],
      }),
    );

    const [first, second] = await lines("Bechi za Dawa");
    expect(first).toContain("zimeuzwa zaidi ya mzigo ulioandikwa");
    expect(second).not.toContain("zimeuzwa");
  });

  it("leads to the product's page on Bidhaa, only where Bidhaa opens it", async () => {
    const one = productStock();
    const { unmount } = show(one);
    expect(
      (
        await screen.findByRole("link", { name: "Bei na taarifa zake" })
      ).getAttribute("href"),
      // Next.js's link adds the slash before the ? only in the built app (trailingSlash).
    ).toBe(`/products/view?id=${one.id}`);
    unmount();

    // A side that stopped selling it still holds some: Bidhaa has no page of it for this person.
    show(
      productStock({
        on_bidhaa: false,
        sides: [sideStock({ sold_here: false })],
      }),
    );
    await sides();
    expect(screen.queryByRole("link", { name: /taarifa/ })).toBeNull();
  });

  it("speaks English to someone who chose it", async () => {
    setLanguage("en");
    show(productStock({ sides: [sideStock({ lots: [lotLeft()] })] }));

    expect(await lines("Batches of Dawa")).toEqual([
      "IVM-014 8 chupa expires 18/01/2027",
    ]);
    expect(
      screen.getByRole("link", { name: "Its prices and details" }),
    ).toBeTruthy();
  });
});

describe("when there is no product to show", () => {
  const paths = () => sent.map((request) => new URL(request.url).pathname);

  it("says a product the server won't show was not found, under Mzigo's own title", async () => {
    const { id } = productStock();
    answer("GET", ME, { status: 200, body: BABA });
    answer("GET", stockRouteOf(id), refusal(404, "not_found"));

    render(<ProductStockScreen id={id} />);

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Hakijapatikana.",
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Mzigo" }),
    ).toBeTruthy();
  });

  it("says so, and asks for no product, when the address names none", async () => {
    answer("GET", ME, { status: 200, body: BABA });

    render(<ProductStockScreen id={null} />);

    expect(
      await screen.findByText("Hakuna bidhaa iliyochaguliwa."),
    ).toBeTruthy();
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(""),
    );
    expect(paths()).toEqual([ME]);
  });

  it("tells someone who works on no side so, and asks for none", async () => {
    answer("GET", ME, { status: 200, body: whoIsHere([]) });

    render(<ProductStockScreen id={productStock().id} />);

    expect(await screen.findByText("Huna ruhusa ya kuona mzigo.")).toBeTruthy();
    expect(paths()).toEqual([ME]);
  });
});
