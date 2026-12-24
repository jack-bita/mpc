// stock-screen.test.tsx — Mzigo says what is left of each product on a side, in the shop's own words (STK-10).
//
//     a line       Amitraz 12.5% 100 ml                     chupa 41
//     lots         bechi 2, ya kwanza inaisha 18/01/2027 · muda umeisha tangu 01/05/2025 · no date known
//     nothing      Hakuna, never "Imeisha"; below zero: the minus, and words that say what it means
//     the sides    a tab each, one side's numbers never under the other's name; no tabs for someone of one side
//     the search   asked once the typing pauses, kept in the address, on the open side alone
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import { bottleOf, STOCK_ROUTE, stockAnswer, stockRow } from "@/test/stock";

import { StockScreen } from "./stock-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";

/** Baba, who sees both sides; Asha, a seller on Dawa alone. */
const BABA = whoIsHere([
  { side: DAWA, permissions: ["report.view"] },
  { side: VYAKULA, permissions: ["report.view"] },
]);
const ASHA = whoIsHere([{ side: DAWA, permissions: ["sale.write"] }]);

type Asked = { side: string | null; q: string };

beforeEach(() => {
  window.history.replaceState(null, "", "/stock/");
});

/** `who` is logged in, and each side's shelf answers what `shelf` says of the question. */
function theShelvesHold(
  shelf: (asked: Asked) => ReturnType<typeof stockAnswer>,
  who = BABA,
): void {
  answer("GET", ME, { status: 200, body: who });
  answer("GET", STOCK_ROUTE, (request) =>
    Response.json(shelf(whatWasAsked(request))),
  );
}

function whatWasAsked(request: Request): Asked {
  const query = new URL(request.url).searchParams;
  return { side: query.get("side"), q: query.get("q") ?? "" };
}

/** What the page asked of the stock, in order. */
function asks(): Asked[] {
  return sent
    .filter((request) => new URL(request.url).pathname === STOCK_ROUTE)
    .map(whatWasAsked);
}

const listOf = (side: string) =>
  screen.findByRole("list", { name: `Kilichobaki upande wa ${side}` });

async function lines(side = "Dawa"): Promise<string[]> {
  return within(await listOf(side))
    .getAllByRole("listitem")
    .map((line) => line.textContent ?? "");
}

const searchBox = () =>
  screen.getByRole<HTMLInputElement>("searchbox", { name: "Tafuta bidhaa" });

describe("Mzigo's lines", () => {
  it("says what is left in the shop's own words", async () => {
    theShelvesHold(() =>
      stockAnswer([
        stockRow(),
        // Counted in pieces and sold by the bottle: never "vipande 20" (Jack, STK-10).
        stockRow({
          name: "Chanjo ya kideri",
          base_unit: "pcs",
          units: [bottleOf("1.000")],
          quantity: "20.000",
        }),
        stockRow({
          name: "Pumba ya mahindi",
          base_unit: "kg",
          units: [
            {
              factor: "50.000",
              word_one: "mfuko",
              word_many: "mifuko",
              is_weighed: false,
              is_default: true,
            },
            {
              factor: "1.000",
              word_one: "kilo",
              word_many: "kilo",
              is_weighed: true,
              is_default: false,
            },
          ],
          quantity: "1335.500",
        }),
      ]),
    );

    render(<StockScreen />);

    expect(await lines()).toEqual([
      "Amitraz 12.5% 100 ml chupa 41",
      "Chanjo ya kideri chupa 20",
      "Pumba ya mahindi mifuko 26 + kilo 35.5",
    ]);
  });

  it("says Hakuna when nothing is left, never Imeisha", async () => {
    // "Imeisha" beside a medicine could be read as an expired one.
    theShelvesHold(() => stockAnswer([stockRow({ quantity: "0.000" })]));

    render(<StockScreen />);

    expect(await lines()).toEqual(["Amitraz 12.5% 100 ml Hakuna"]);
    expect(screen.queryByText(/imeisha/i)).toBeNull();
  });

  it("shows a number below zero with its minus, and says what it means", async () => {
    // The number never stops a real sale (D10): more was sold than the book says came in.
    theShelvesHold(() => stockAnswer([stockRow({ quantity: "-0.300" })]));

    render(<StockScreen />);

    const [line] = await lines();
    expect(line).toMatch(/^Amitraz 12.5% 100 ml [-−]\(chupa 3\)/);
    expect(line).toContain("zimeuzwa zaidi ya mzigo ulioandikwa");
  });

  it("marks a product no longer sold, whose goods are still on the shelf", async () => {
    theShelvesHold(() => stockAnswer([stockRow({ sold_here: false })]));

    render(<StockScreen />);

    expect((await lines())[0]).toContain("haiuzwi tena");
  });

  it.each([
    ["one lot", { lots: 1, first_expiry: "2028-05-07" }, "inaisha 07/05/2028"],
    [
      "two lots",
      { lots: 2, first_expiry: "2027-01-18" },
      "bechi 2, ya kwanza inaisha 18/01/2027",
    ],
    // Still good on the day it names: a box is used up to its date.
    ["a lot of today", { lots: 1, first_expiry: "2026-12-24" }, "inaisha leo"],
    [
      "a date gone by",
      { lots: 1, first_expiry: "2026-12-23" },
      "muda umeisha tangu 23/12/2026",
    ],
    [
      "two lots, the first date gone by",
      { lots: 2, first_expiry: "2025-05-01" },
      "bechi 2, ya kwanza muda umeisha tangu 01/05/2025",
    ],
    [
      "a date nobody could read",
      { lots: 1, first_expiry: null },
      "tarehe ya kuisha haijulikani",
    ],
  ])("says when the first lot expires: %s", async (_what, fields, words) => {
    theShelvesHold(() => stockAnswer([stockRow(fields)]));

    render(<StockScreen />);

    expect(await lines()).toEqual([`Amitraz 12.5% 100 ml chupa 41 ${words}`]);
  });
});

describe("Mzigo's sides", () => {
  const bySide = ({ side }: Asked) =>
    stockAnswer([
      side === DAWA.id
        ? stockRow()
        : stockRow({ name: "Layers mash", quantity: "0.500" }),
    ]);

  it("opens on the first side, and keeps the one that is tapped in the address", async () => {
    theShelvesHold(bySide);

    render(<StockScreen />);
    expect(await lines("Dawa")).toEqual(["Amitraz 12.5% 100 ml chupa 41"]);
    fireEvent.click(screen.getByRole("tab", { name: "Vyakula" }));

    expect(await lines("Vyakula")).toEqual(["Layers mash chupa 5"]);
    expect(new URLSearchParams(window.location.search).get("side")).toBe(
      VYAKULA.id,
    );
    // One side at a time: the other is asked only once its tab is opened.
    expect(asks().map((asked) => asked.side)).toEqual([DAWA.id, VYAKULA.id]);
  });

  it("opens on the side its address names, and on the first for one it doesn't know", async () => {
    window.history.replaceState(null, "", `/stock/?side=${VYAKULA.id}`);
    theShelvesHold(bySide);
    const { unmount } = render(<StockScreen />);
    expect(await lines("Vyakula")).toEqual(["Layers mash chupa 5"]);
    unmount();

    window.history.replaceState(null, "", "/stock/?side=jirani");
    render(<StockScreen />);
    expect(await lines("Dawa")).toEqual(["Amitraz 12.5% 100 ml chupa 41"]);
  });

  it("never shows one side's numbers while the other's are on their way", async () => {
    // Dawa's bottles under Vyakula's tab, for the seconds a slow answer takes, would be read as Vyakula's.
    answer("GET", ME, { status: 200, body: BABA });
    answer("GET", STOCK_ROUTE, (request) =>
      whatWasAsked(request).side === DAWA.id
        ? Response.json(stockAnswer([stockRow()]))
        : new Promise<Response>(() => undefined),
    );

    render(<StockScreen />);
    await lines("Dawa");
    fireEvent.click(screen.getByRole("tab", { name: "Vyakula" }));

    expect(await screen.findByText("Subiri kidogo…")).toBeTruthy();
    expect(screen.queryByText("Amitraz 12.5% 100 ml")).toBeNull();
  });

  it("shows no tabs to someone of one side, only its name", async () => {
    theShelvesHold(bySide, ASHA);

    render(<StockScreen />);

    await lines("Dawa");
    expect(screen.queryByRole("tab")).toBeNull();
    expect(screen.getByRole("heading", { name: "Dawa" })).toBeTruthy();
  });

  it("says so to someone who works on no side, and asks nothing", async () => {
    theShelvesHold(bySide, whoIsHere([]));

    render(<StockScreen />);

    expect(await screen.findByText("Huna ruhusa ya kuona mzigo.")).toBeTruthy();
    expect(asks()).toEqual([]);
  });
});

describe("Mzigo's search", () => {
  it("asks once the typing pauses, on the open side, and keeps the search in the address", async () => {
    theShelvesHold(({ q }) =>
      stockAnswer(
        q === "kupe"
          ? [stockRow()]
          : [stockRow({ name: "Albendazole 2.5% 1 L" }), stockRow()],
      ),
    );

    render(<StockScreen />);
    expect(await lines()).toHaveLength(2);
    for (const typed of ["k", "ku", "kup", "kupe"])
      fireEvent.change(searchBox(), { target: { value: typed } });

    await waitFor(async () => expect(await lines()).toHaveLength(1));
    expect(asks()).toEqual([
      { side: DAWA.id, q: "" },
      { side: DAWA.id, q: "kupe" },
    ]);
    expect(new URLSearchParams(window.location.search).get("q")).toBe("kupe");
  });

  it("opens with the search its address holds, and keeps it on the other side", async () => {
    window.history.replaceState(null, "", "/stock/?q=mash");
    theShelvesHold(({ side }) =>
      stockAnswer(
        side === VYAKULA.id ? [stockRow({ name: "Layers mash" })] : [],
      ),
    );

    render(<StockScreen />);

    expect(
      await screen.findByText("Hakuna bidhaa inayolingana na “mash”."),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Vyakula" }));
    expect(await lines("Vyakula")).toHaveLength(1);
    expect(searchBox().value).toBe("mash");
  });

  it("says when the products only come close to what was typed", async () => {
    window.history.replaceState(null, "", "/stock/?q=amitaz");
    theShelvesHold(() => stockAnswer([stockRow()], { close: true }));

    render(<StockScreen />);

    expect(
      await screen.findByText(
        "Hakuna inayolingana na “amitaz”. Zinazokaribia:",
      ),
    ).toBeTruthy();
  });

  it("says when a side has no product at all", async () => {
    theShelvesHold(() => stockAnswer([]));

    render(<StockScreen />);

    expect(
      await screen.findByText("Bado hakuna bidhaa upande huu."),
    ).toBeTruthy();
  });

  it("puts the keyboard in the search box with /", async () => {
    theShelvesHold(() => stockAnswer([stockRow()]));

    render(<StockScreen />);
    await lines();
    fireEvent.keyDown(document.body, { key: "/" });

    expect(document.activeElement).toBe(searchBox());
  });

  it("shows the server's refusal", async () => {
    answer("GET", ME, { status: 200, body: BABA });
    answer("GET", STOCK_ROUTE, refusal(403, "permission_denied"));

    render(<StockScreen />);

    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
