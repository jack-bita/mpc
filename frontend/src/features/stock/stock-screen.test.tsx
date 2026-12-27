// stock-screen.test.tsx — Mzigo says what is left of each product on a side, in the shop's own words (STK-10).
//
//     a line       Amitraz 12.5% 100 ml                     chupa 41, its name a link to the product's own page
//     lots         bechi 2, ya kwanza inaisha 18/01/2027 · muda umeisha tangu 01/05/2025 · no date known
//     nothing      Hakuna, never "Imeisha"; below zero: the minus, and words that say what it means
//     the sides    a tab each, one side's numbers never under the other's name; no tabs for someone of one side
//     the search   asked once the typing pauses, kept in the address, on the open side alone
//     Panga        A hadi Z or Z hadi A, and 10, 20, 50 or 100 at a time, in a sheet, kept in the address
//     the pages    "11–20 kati ya 23" between ‹ and ›; anything that changes the list goes back to the first
//     the button   Zinazokaribia kuisha muda: 3, to the page of what expires soon (STK-11), for every side together
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DAWA, DAWA_LAPTOP_ANSWER, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { render } from "@/test/render";
import { router } from "@/test/router";
import { LAPTOPS_ROUTE } from "@/test/sales";
import {
  bottleOf,
  EXPIRING_ROUTE,
  expiringAnswer,
  expiringLot,
  STOCK_ROUTE,
  stockAnswer,
  stockRow,
} from "@/test/stock";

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

type Asked = {
  side: string | null;
  q: string;
  order: string | null;
  size: number;
  page: number;
};

beforeEach(() => {
  window.history.replaceState(null, "", "/stock/");
});

/** `who` is logged in, and each side's shelf answers what `shelf` says of the question. */
function theShelvesHold(
  shelf: (asked: Asked) => ReturnType<typeof stockAnswer>,
  who = BABA,
): void {
  answer("GET", ME, { status: 200, body: who });
  // No laptop to tell of: stock-left-open.test.tsx is about them.
  answer("GET", LAPTOPS_ROUTE, { status: 200, body: [] });
  // Nothing near its date, but where a test says otherwise.
  answer("GET", EXPIRING_ROUTE, { status: 200, body: expiringAnswer([]) });
  answer("GET", STOCK_ROUTE, (request) =>
    Response.json(shelf(whatWasAsked(request))),
  );
}

function whatWasAsked(request: Request): Asked {
  const query = new URL(request.url).searchParams;
  return {
    side: query.get("side"),
    q: query.get("q") ?? "",
    order: query.get("order"),
    size: Number(query.get("size")),
    page: Number(query.get("page")),
  };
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

  it("opens the product's own page from its name", async () => {
    const row = stockRow();
    theShelvesHold(() => stockAnswer([row]));

    render(<StockScreen />);

    expect(
      within(await listOf("Dawa"))
        .getByRole("link", { name: "Amitraz 12.5% 100 ml" })
        .getAttribute("href"),
      // Next.js's link adds the slash before the ? only in the built app (trailingSlash).
    ).toBe(`/stock/view?id=${row.id}`);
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
    // Nor what expires soon: its button isn't there to say it.
    expect(
      sent.filter(({ url }) => new URL(url).pathname === EXPIRING_ROUTE),
    ).toEqual([]);
  });
});

describe("Mzigo's way to what expires soon", () => {
  const button = (name: string) => screen.findByRole("link", { name });
  const soonest = (how: Parameters<typeof answer>[2]) => {
    theShelvesHold(() => stockAnswer([stockRow()]));
    answer("GET", EXPIRING_ROUTE, how);
  };

  it("says how many lots, and leads to their page", async () => {
    // The server's count, not the lines': it answers a hundred lines at most.
    soonest({
      status: 200,
      body: expiringAnswer([expiringLot(), expiringLot()], { count: 1300 }),
    });

    render(<StockScreen />);

    expect(
      (await button("Zinazokaribia kuisha muda: 1,300")).getAttribute("href"),
    ).toBe("/stock/expiring");
  });

  it("says 0 when none is near, so the owner knows it was looked at", async () => {
    soonest({ status: 200, body: expiringAnswer([]) });

    render(<StockScreen />);

    expect(await button("Zinazokaribia kuisha muda: 0")).toBeTruthy();
  });

  it.each([
    ["until the answer comes", () => new Promise<Response>(() => undefined)],
    ["when the server can't say", refusal(404, "not_found")],
  ])("leads there with no number %s", async (_when, how) => {
    // Never 0, which would say that nothing expires. And the shelf is there all the same, with no alarm above it.
    soonest(how);

    render(<StockScreen />);
    await lines();

    expect(await button("Zinazokaribia kuisha muda")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("counts every side the person sees, whichever is open", async () => {
    soonest({ status: 200, body: expiringAnswer([expiringLot()]) });
    render(<StockScreen />);
    await button("Zinazokaribia kuisha muda: 1");

    fireEvent.click(screen.getByRole("tab", { name: "Vyakula" }));
    await listOf("Vyakula");

    expect(await button("Zinazokaribia kuisha muda: 1")).toBeTruthy();
  });

  it("is there for a seller of one side, and for nobody who works on none", async () => {
    theShelvesHold(() => stockAnswer([stockRow()]), ASHA);
    const page = render(<StockScreen />);
    expect(await button("Zinazokaribia kuisha muda: 0")).toBeTruthy();
    page.unmount();

    theShelvesHold(() => stockAnswer([]), whoIsHere([]));
    render(<StockScreen />);
    await screen.findByText("Huna ruhusa ya kuona mzigo.");
    expect(screen.queryByRole("link", { name: /kuisha muda/ })).toBeNull();
  });
});

describe("Mzigo's arrow", () => {
  it.each([
    ["the office's home page, in a password's session", null, "/office/"],
    ["the PIN screen's welcome, on the shop's laptop", DAWA_LAPTOP_ANSWER, "/"],
  ])("leads from a fresh tab to %s", async (_where, laptop, home) => {
    const history = vi
      .spyOn(window.history, "length", "get")
      .mockReturnValue(1);
    theShelvesHold(() => stockAnswer([stockRow()]), {
      ...ASHA,
      device: laptop?.device ?? null,
      home_side: laptop?.home_side ?? null,
    });
    render(<StockScreen />);
    await listOf("Dawa");

    fireEvent.click(screen.getByRole("button", { name: "Rudi ulipotoka" }));

    expect(router.push).toHaveBeenCalledWith(home);
    history.mockRestore();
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
    expect(asks().map(({ side, q }) => [side, q])).toEqual([
      [DAWA.id, ""],
      [DAWA.id, "kupe"],
    ]);
    expect(new URLSearchParams(window.location.search).get("q")).toBe("kupe");
  });

  it("writes a search still in its pause before a tapped product opens, from the first page", async () => {
    // Else the product's page, on its way, is thrown away as the address changes, and the tap does nothing
    // (search-in-address.ts).
    window.history.replaceState(null, "", "/stock/?size=10&page=2");
    theShelvesHold(({ page }) =>
      stockAnswer([stockRow()], { page, count: 11 }),
    );
    render(<StockScreen />);
    const name = within(await listOf("Dawa")).getByRole("link", {
      name: "Amitraz 12.5% 100 ml",
    });
    let atTheTap = "";
    name.addEventListener("click", (event) => {
      // The test has no page to open.
      event.preventDefault();
      atTheTap = window.location.search;
    });

    fireEvent.change(searchBox(), { target: { value: "amitraz" } });
    fireEvent.click(name);

    expect(atTheTap).toBe("?size=10&q=amitraz");
    // Page 2 of the new search is never asked.
    await waitFor(() =>
      expect(asks().map(({ q, page }) => [q, page])).toEqual([
        ["", 2],
        ["amitraz", 1],
      ]),
    );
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

/** A shelf of 23 products, Bidhaa 01 to Bidhaa 23, paged and ordered as the server does it. */
function twentyThree({ order, size, page }: Asked) {
  const names = Array.from(
    { length: 23 },
    (_, at) => `Bidhaa ${String(at + 1).padStart(2, "0")}`,
  );
  if (order === "za") names.reverse();
  const pages = Math.ceil(names.length / size);
  const shown = Math.min(page, pages);
  return stockAnswer(
    names
      .slice((shown - 1) * size, shown * size)
      .map((name) => stockRow({ name })),
    { count: names.length, size, pages, page: shown },
  );
}

const button = (name: string) => screen.getByRole("button", { name });
const firstLine = async () => (await lines())[0]?.slice(0, "Bidhaa 01".length);
const inTheAddress = () =>
  Object.fromEntries(new URLSearchParams(window.location.search));
const greyedOut = (name: string) =>
  button(name).getAttribute("aria-disabled") === "true";

/** Panga: picks each of `rows`, then Onyesha. */
async function arrange(...rows: string[]): Promise<void> {
  fireEvent.click(button("Panga"));
  const sheet = within(await screen.findByRole("dialog", { name: "Panga" }));
  for (const row of rows)
    fireEvent.click(sheet.getByRole("radio", { name: row }));
  fireEvent.click(sheet.getByRole("button", { name: "Onyesha" }));
}

describe("Panga", () => {
  it("asks for A to Z, 20 at a time, until told otherwise", async () => {
    theShelvesHold(twentyThree);

    render(<StockScreen />);

    expect(await lines()).toHaveLength(20);
    expect(asks()).toEqual([
      { side: DAWA.id, q: "", order: "az", size: 20, page: 1 },
    ]);
    fireEvent.click(button("Panga"));
    const sheet = within(await screen.findByRole("dialog", { name: "Panga" }));
    expect(
      sheet
        .getAllByRole("radio")
        .map((row) => [
          row.closest("label")?.textContent,
          row.getAttribute("aria-checked"),
        ]),
    ).toEqual([
      ["A hadi Z", "true"],
      ["Z hadi A", "false"],
      ["10", "false"],
      ["20", "true"],
      ["50", "false"],
      ["100", "false"],
    ]);
  });

  it("shows the list in the order and size picked, and keeps them in the address", async () => {
    theShelvesHold(twentyThree);
    render(<StockScreen />);
    await lines();

    await arrange("Z hadi A", "10");

    await waitFor(async () => expect(await lines()).toHaveLength(10));
    expect(await firstLine()).toBe("Bidhaa 23");
    expect(inTheAddress()).toEqual({ order: "za", size: "10" });
    // One question for the two choices, not one each.
    expect(asks().slice(1)).toEqual([
      { side: DAWA.id, q: "", order: "za", size: 10, page: 1 },
    ]);
  });

  it("says nothing in the address of the order and size the page opens with", async () => {
    window.history.replaceState(null, "", "/stock/?order=za&size=10");
    theShelvesHold(twentyThree);
    render(<StockScreen />);
    expect(await firstLine()).toBe("Bidhaa 23");

    await arrange("A hadi Z", "20");

    await waitFor(async () => expect(await firstLine()).toBe("Bidhaa 01"));
    expect(inTheAddress()).toEqual({});
  });

  it("leaves the list as it was on Ghairi", async () => {
    theShelvesHold(twentyThree);
    render(<StockScreen />);
    await lines();

    fireEvent.click(button("Panga"));
    const sheet = within(await screen.findByRole("dialog", { name: "Panga" }));
    fireEvent.click(sheet.getByRole("radio", { name: "Z hadi A" }));
    fireEvent.click(sheet.getByRole("button", { name: "Ghairi" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await firstLine()).toBe("Bidhaa 01");
    expect(asks()).toHaveLength(1);
  });

  it("opens as its address says, and as usual for what the address gets wrong", async () => {
    window.history.replaceState(null, "", "/stock/?order=za&size=10&page=3");
    theShelvesHold(twentyThree);
    const { unmount } = render(<StockScreen />);
    expect(await firstLine()).toBe("Bidhaa 03");
    expect(await lines()).toHaveLength(3);
    unmount();

    // Typed by hand: the server would refuse each, and a page that opens on a refusal helps nobody.
    window.history.replaceState(null, "", "/stock/?order=bei&size=7&page=-2");
    render(<StockScreen />);
    expect(await firstLine()).toBe("Bidhaa 01");
    expect(asks().at(-1)).toMatchObject({ order: "az", size: 20, page: 1 });
  });

  it("cuts a search in the address to the longest the server takes, as the box does", async () => {
    // The box stops at 100 letters, but a pasted address doesn't: the server would refuse 101, and the page open on that.
    window.history.replaceState(null, "", `/stock/?q=${"b".repeat(101)}`);
    theShelvesHold(twentyThree);

    render(<StockScreen />);
    await lines();

    expect(asks().map(({ q }) => q)).toEqual(["b".repeat(100)]);
    expect(searchBox().value).toBe("b".repeat(100));
  });
});

describe("Mzigo's pages", () => {
  const range = () =>
    screen.getByRole("navigation", { name: "Kurasa" }).textContent;

  it("moves by ‹ and ›, says which products these are, and stops at each end", async () => {
    window.history.replaceState(null, "", "/stock/?size=10");
    theShelvesHold(twentyThree);

    render(<StockScreen />);
    await lines();
    expect(range()).toBe("1–10 kati ya 23");
    // Greyed out, and still there: a button that went would take the keyboard's place with it.
    expect([
      greyedOut("Ukurasa uliotangulia"),
      greyedOut("Ukurasa unaofuata"),
    ]).toEqual([true, false]);

    fireEvent.click(button("Ukurasa unaofuata"));
    await waitFor(() => expect(range()).toBe("11–20 kati ya 23"));
    expect(inTheAddress()).toEqual({ size: "10", page: "2" });
    fireEvent.click(button("Ukurasa unaofuata"));
    await waitFor(() => expect(range()).toBe("21–23 kati ya 23"));
    expect(greyedOut("Ukurasa unaofuata")).toBe(true);

    fireEvent.click(button("Ukurasa uliotangulia"));
    fireEvent.click(button("Ukurasa uliotangulia"));
    await waitFor(() => expect(range()).toBe("1–10 kati ya 23"));
    expect(inTheAddress()).toEqual({ size: "10" });
  });

  it("counts the products of a list that fits, with no arrows", async () => {
    theShelvesHold(() => stockAnswer([stockRow(), stockRow()]));

    render(<StockScreen />);

    expect(await screen.findByText("1–2 kati ya 2")).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Ukurasa unaofuata" }),
    ).toBeNull();
  });

  it("goes back to the first page when the search, the side or Panga changes the list", async () => {
    // Page 3 of Dawa says nothing of page 3 of Vyakula, nor of what "kupe" finds.
    const onPageThree = async () => {
      window.history.replaceState(null, "", "/stock/?size=10&page=3");
      const page = render(<StockScreen />);
      await waitFor(() => expect(range()).toBe("21–23 kati ya 23"));
      return page;
    };
    theShelvesHold(twentyThree);

    const first = await onPageThree();
    fireEvent.change(searchBox(), { target: { value: "bidhaa" } });
    await waitFor(() =>
      expect(inTheAddress()).toEqual({ size: "10", q: "bidhaa" }),
    );
    await waitFor(() => expect(range()).toBe("1–10 kati ya 23"));
    first.unmount();

    const second = await onPageThree();
    fireEvent.click(screen.getByRole("tab", { name: "Vyakula" }));
    await lines("Vyakula");
    expect(inTheAddress()).toEqual({ size: "10", side: VYAKULA.id });
    second.unmount();

    await onPageThree();
    await arrange("50");
    await waitFor(() => expect(inTheAddress()).toEqual({ size: "50" }));

    // Never page 3 of the new list on the way there.
    expect(
      asks().filter(
        ({ page, q, side, size }) =>
          page === 3 && (q !== "" || side !== DAWA.id || size !== 10),
      ),
    ).toEqual([]);
  });

  it("starts a new search at its first page when › is tapped right after typing", async () => {
    // The arrow belongs to the list on show, page 2 of everything: never page 3 of what was typed.
    window.history.replaceState(null, "", "/stock/?size=10&page=2");
    theShelvesHold(twentyThree);
    render(<StockScreen />);
    await waitFor(() => expect(range()).toBe("11–20 kati ya 23"));

    fireEvent.change(searchBox(), { target: { value: "bidhaa" } });
    fireEvent.click(button("Ukurasa unaofuata"));

    await waitFor(() => expect(range()).toBe("1–10 kati ya 23"));
    expect(inTheAddress()).toEqual({ size: "10", q: "bidhaa" });
    expect(asks().map(({ q, page }) => [q, page])).toEqual([
      ["", 2],
      ["bidhaa", 1],
    ]);
  });

  it("shows the last page for an address past the end, and moves from there", async () => {
    // Products were stopped since the address was kept.
    window.history.replaceState(null, "", "/stock/?size=10&page=9");
    theShelvesHold(twentyThree);

    render(<StockScreen />);
    await lines();

    expect(range()).toBe("21–23 kati ya 23");
    fireEvent.click(button("Ukurasa uliotangulia"));
    await waitFor(() => expect(range()).toBe("11–20 kati ya 23"));
  });

  it("brings the top of the new page into sight, with the keyboard still on the arrow", async () => {
    // › stands under the last line of a long page: without this, the new page would open at its end.
    const intoSight = vi.spyOn(Element.prototype, "scrollIntoView");
    window.history.replaceState(null, "", "/stock/?size=10");
    theShelvesHold(twentyThree);
    render(<StockScreen />);
    await lines();
    expect(intoSight).not.toHaveBeenCalled();
    button("Ukurasa unaofuata").focus();

    fireEvent.click(button("Ukurasa unaofuata"));
    await waitFor(() => expect(range()).toBe("11–20 kati ya 23"));

    expect(intoSight).toHaveBeenCalledTimes(1);
    expect((intoSight.mock.contexts[0] as Element).textContent).toContain(
      "Bidhaa 11",
    );
    expect(document.activeElement).toBe(button("Ukurasa unaofuata"));
    intoSight.mockRestore();
  });

  it("says a page is on its way under the list, and takes a second tap on › as one more page", async () => {
    window.history.replaceState(null, "", "/stock/?size=10");
    answer("GET", ME, { status: 200, body: BABA });
    let slowly = false;
    answer("GET", STOCK_ROUTE, (request) =>
      slowly
        ? new Promise<Response>(() => undefined)
        : Response.json(twentyThree(whatWasAsked(request))),
    );
    render(<StockScreen />);
    await lines();
    slowly = true;

    fireEvent.click(button("Ukurasa unaofuata"));
    await waitFor(() => expect(range()).toBe("Subiri kidogo…"));
    fireEvent.click(button("Ukurasa unaofuata"));

    await waitFor(() => expect(asks().at(-1)?.page).toBe(3));
    // Not a search: nothing is said by the box.
    expect(screen.queryByText("Inatafuta…")).toBeNull();
    // Page 1's lines are still there to read meanwhile.
    expect(await firstLine()).toBe("Bidhaa 01");
  });

  it("keeps the lines and the arrows when a page can't be read, and › asks for it again", async () => {
    window.history.replaceState(null, "", "/stock/?size=10");
    answer("GET", ME, { status: 200, body: BABA });
    answer("GET", LAPTOPS_ROUTE, { status: 200, body: [] });
    let answers: "well" | "badly" | "slowly" = "well";
    let sendIt = (): void => undefined;
    answer("GET", STOCK_ROUTE, (request) => {
      const well = () => Response.json(twentyThree(whatWasAsked(request)));
      if (answers === "badly")
        return Response.json({ code: "not_found" }, { status: 404 });
      if (answers === "well") return well();
      return new Promise<Response>((resolve) => {
        sendIt = () => resolve(well());
      });
    });
    render(<StockScreen />);
    await lines();
    answers = "badly";

    fireEvent.click(button("Ukurasa unaofuata"));

    // The reason, over the page he was reading: the same list, so its lines are still true.
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(await firstLine()).toBe("Bidhaa 01");
    expect(range()).toBe("1–10 kati ya 23");
    // The arrows move from the lines on show: nothing comes before page 1, whatever page was asked for.
    expect(greyedOut("Ukurasa uliotangulia")).toBe(true);

    answers = "slowly";
    fireEvent.click(button("Ukurasa unaofuata"));
    // Said, as at any press of ›: a press that changes nothing on the page looks like a broken button.
    await waitFor(() => expect(range()).toBe("Subiri kidogo…"));
    expect(screen.queryByRole("alert")).toBeNull();
    sendIt();

    await waitFor(() => expect(range()).toBe("11–20 kati ya 23"));
    expect(await firstLine()).toBe("Bidhaa 11");
    expect(asks().map(({ page }) => page)).toEqual([1, 2, 2]);
  });
});
