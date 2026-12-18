// price-history.test.tsx — Historia ya bei (CAT-5): every price of a product's vipimo, newest day first, each with its
// day, its kipimo, its prices, who set it (the seed's: Mfumo) and why; Onyesha zaidi for more; then the buying prices,
// with where each came from, only for someone the server sends a buying price, as the rest never even ask for them;
// and the link under Vipimo that opens the page.
//
//     Historia ya bei · Pumba ya mahindi
//     Bei za kuuza
//       07/01/2030 · Mfuko 50 kg    TSh 68,000 · jumla 65,000 · chini 63,000    Meneja · Bei mpya ya msambazaji
//       18/12/2026 · Kilo           TSh 1,400                                    Mfumo
//     Bei za kununua
//       07/01/2030 · TSh 1,180 kwa kg · Imeandikwa                               Meneja
import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, sent } from "@/test/fake-server";
import { product, productRoute, SELLER } from "@/test/products";
import { render } from "@/test/render";

import { forgetNews } from "./page-news";
import { PriceHistoryScreen } from "./price-history";
import { ProductScreen } from "./product-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const OWNER = whoIsHere([
  { side: DAWA, permissions: ["price.change", "cost.view"] },
  { side: VYAKULA, permissions: ["price.change", "cost.view"] },
]);

const PUMBA = product();
const PRICES = `${productRoute(PUMBA.id)}price-history/`;
const COSTS = `${productRoute(PUMBA.id)}cost-history/`;
/** Pumba as the owner reads it: with a buying price, so its page asks for their history. */
const OWNERS_PUMBA = product({
  buying: {
    today: { effective_from: "2026-12-18", cost: "1100.00" },
    coming: [],
  },
  may_set_cost: true,
});

/** One price row, Meneja's bag from Monday unless told otherwise. */
function priceRow(fields: Record<string, unknown> = {}) {
  return {
    id: "019a9000-0000-7000-8000-0000000000p1",
    effective_from: "2030-01-07",
    unit_name: "Mfuko 50 kg",
    retail: "68000.00",
    jumla: "65000.00",
    floor: "63000.00",
    note: "Bei mpya ya msambazaji",
    set_by: "Meneja",
    created_at: "2026-12-18T06:00:00Z",
    ...fields,
  };
}

/** One buying price row, Meneja's from Monday, typed, unless told otherwise. */
function costRow(fields: Record<string, unknown> = {}) {
  return {
    id: "019a9000-0000-7000-8000-0000000000c1",
    effective_from: "2030-01-07",
    cost: "1180.00",
    came_from: "manual",
    set_by: "Meneja",
    created_at: "2026-12-18T06:00:00Z",
    ...fields,
  };
}

/** A route that answers its pages by cursor, "" for the first. */
function pages(
  route: string,
  byCursor: Record<string, { next: string | null; results: unknown[] }>,
) {
  answer("GET", route, (request) => {
    const cursor = new URL(request.url).searchParams.get("cursor") ?? "";
    return Response.json({
      previous: null,
      ...(byCursor[cursor] ?? { next: null, results: [] }),
    });
  });
}

function opened(me: unknown, body: typeof PUMBA) {
  answer("GET", ME, { status: 200, body: me });
  answer("GET", productRoute(body.id), { status: 200, body });
  render(<PriceHistoryScreen id={body.id} />);
}

const asked = (route: string) =>
  sent.filter(
    (request) =>
      request.method === "GET" && new URL(request.url).pathname === route,
  );

/** A row's words, the money's non-breaking space read as a plain one ("TSh 68,000", formatMoney). */
const words = (row: HTMLElement | undefined) =>
  row?.textContent?.replace(/\s+/g, " ");

const list = async (name: string) =>
  within(await screen.findByRole("region", { name })).findAllByRole("listitem");

describe("Historia ya bei", () => {
  it("lists every price newest day first, with its kipimo, who set it and why; the seed's say Mfumo", async () => {
    pages(PRICES, {
      "": {
        next: null,
        results: [
          priceRow(),
          priceRow({
            id: "019a9000-0000-7000-8000-0000000000p2",
            effective_from: "2026-12-18",
            unit_name: "Kilo",
            retail: "1400.00",
            jumla: null,
            floor: null,
            note: "",
            set_by: null,
          }),
        ],
      },
    });
    opened(SELLER, PUMBA);

    expect(
      screen.getByRole("heading", { level: 1, name: "Historia ya bei" }),
    ).toBeTruthy();
    expect(await screen.findByText("Pumba ya mahindi")).toBeTruthy();
    const [bag, kilo] = await list("Bei za kuuza");
    expect(words(bag)).toContain("07/01/2030 · Mfuko 50 kg");
    expect(words(bag)).toContain("TSh 68,000 · jumla 65,000 · chini 63,000");
    expect(words(bag)).toContain("Meneja · Bei mpya ya msambazaji");
    expect(words(kilo)).toContain("18/12/2026 · Kilo");
    expect(words(kilo)).toContain("TSh 1,400");
    expect(words(kilo)).toContain("Mfumo");
  });

  it("brings the next page with Onyesha zaidi", async () => {
    pages(PRICES, {
      "": {
        next: `http://testserver${PRICES}?cursor=two`,
        results: [priceRow()],
      },
      two: {
        next: null,
        results: [
          priceRow({
            id: "019a9000-0000-7000-8000-0000000000p2",
            effective_from: "2026-12-01",
          }),
        ],
      },
    });
    opened(SELLER, PUMBA);

    expect(await list("Bei za kuuza")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Onyesha zaidi" }));
    await vi.waitFor(async () =>
      expect(await list("Bei za kuuza")).toHaveLength(2),
    );
    expect(screen.queryByRole("button", { name: "Onyesha zaidi" })).toBeNull();
  });

  it("shows the buying prices, with where each came from, to someone the server sends one", async () => {
    pages(PRICES, { "": { next: null, results: [priceRow()] } });
    pages(COSTS, {
      "": {
        next: null,
        results: [
          costRow(),
          costRow({
            id: "019a9000-0000-7000-8000-0000000000c2",
            effective_from: "2026-12-01",
            cost: "1100.00",
            came_from: "delivery",
            set_by: null,
          }),
        ],
      },
    });
    opened(OWNER, OWNERS_PUMBA);

    const [typed, delivered] = await list("Bei za kununua");
    expect(words(typed)).toContain(
      "07/01/2030 · TSh 1,180 kwa kg · Imeandikwa",
    );
    expect(words(typed)).toContain("Meneja");
    expect(words(delivered)).toContain(
      "01/12/2026 · TSh 1,100 kwa kg · Mzigo ulioingia",
    );
    expect(words(delivered)).toContain("Mfumo");
  });

  it("neither shows nor asks for the buying prices of someone the server sends none", async () => {
    pages(PRICES, { "": { next: null, results: [priceRow()] } });
    opened(SELLER, PUMBA);

    expect(await list("Bei za kuuza")).toHaveLength(1);
    expect(screen.queryByRole("region", { name: "Bei za kununua" })).toBeNull();
    expect(asked(COSTS)).toHaveLength(0);
  });

  it("says when there are none yet", async () => {
    pages(PRICES, { "": { next: null, results: [] } });
    pages(COSTS, { "": { next: null, results: [] } });
    opened(OWNER, OWNERS_PUMBA);

    expect(
      await within(
        await screen.findByRole("region", { name: "Bei za kuuza" }),
      ).findByText("Bado hakuna bei."),
    ).toBeTruthy();
    expect(
      await within(
        await screen.findByRole("region", { name: "Bei za kununua" }),
      ).findByText("Bado hakuna bei ya kununua."),
    ).toBeTruthy();
  });

  it("opens from the link under Vipimo on the product's page", async () => {
    forgetNews();
    answer("GET", ME, { status: 200, body: SELLER });
    answer("GET", productRoute(PUMBA.id), { status: 200, body: PUMBA });
    render(<ProductScreen id={PUMBA.id} />);

    const units = await screen.findByRole("region", {
      name: "Vipimo na bei za leo",
    });
    expect(
      within(units)
        .getByRole("link", { name: "Historia ya bei" })
        .getAttribute("href"),
    ).toMatch(
      /^\/products\/history\/?\?id=019a9000-0000-7000-8000-00000000aaaa$/,
    );
  });
});
