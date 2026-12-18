// price-sheet.test.tsx — Badilisha bei, one Sheet for every kipimo of a product (CAT-5, Jack: one Sheet, 18 Dec 2026),
// and the coming prices its page shows under each kipimo.
//
//     Pumba:   Vipimo na bei za leo [Badilisha bei] → Sheet: Kuanzia lini 07/01/2030
//                Mfuko 50 kg  68000 · 65000 · 63000      Kilo  1450 · – · –      Sababu: Bei mpya ya msambazaji
//              → "Bei mpya za Pumba ya mahindi zitaanza 07/01/2030." · "Kuanzia 07/01/2030: TSh 68,000 · …" under the bag
//
// And: only the vipimo whose boxes changed are sent; nothing changed, nothing sent; the Sheet's own checks beside their
// boxes; the server's beside each kipimo's boxes, by its place in what was sent, and beside the day; the boxes show the
// chosen day's prices, so a kipimo left alone never takes back its price to come (CAT-5's review), and one typed back
// to today's numbers on its day does; a page left open overnight opens at the price that started since; the same
// boxes tried again send the same ids; a product stopped meanwhile closes the Sheet with the server's words; who may
// not, or a stopped product, has no button.
import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { product, productRoute } from "@/test/products";
import { render } from "@/test/render";

import { forgetNews } from "./page-news";
import { ProductScreen } from "./product-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const MANAGER = whoIsHere([
  { side: DAWA, permissions: ["product.manage", "price.change"] },
  { side: VYAKULA, permissions: ["product.manage", "price.change"] },
]);

// Pumba with its bag at 65,000 (62,000, 60,000) and its kilo at 1,400, neither with a price to come.
const PUMBA = product();
const PRICES = `${productRoute(PUMBA.id)}prices/`;
// A day to come, far enough to stay one whatever day the tests run.
const MONDAY = "2030-01-07";
const BAG = PUMBA.units[0]!;
const KILO = PUMBA.units[1]!;

/** Pumba as the server answers once Monday's raise is saved: the new prices under each kipimo. */
const RAISED = {
  ...PUMBA,
  units: [
    {
      ...BAG,
      coming: [
        {
          effective_from: MONDAY,
          retail: "68000.00",
          jumla: "65000.00",
          floor: "63000.00",
        },
      ],
    },
    {
      ...KILO,
      coming: [
        {
          effective_from: MONDAY,
          retail: "1450.00",
          jumla: null,
          floor: null,
        },
      ],
    },
  ],
};

function opened(body: typeof PUMBA = PUMBA) {
  forgetNews();
  answer("GET", ME, { status: 200, body: MANAGER });
  answer("GET", productRoute(body.id), { status: 200, body });
  render(<ProductScreen id={body.id} />);
}

/** What the page sent to the prices' route: their bodies, in order. */
async function posts(): Promise<Record<string, unknown>[]> {
  const found = sent.filter(
    (request) =>
      request.method === "POST" && new URL(request.url).pathname === PRICES,
  );
  return Promise.all(found.map((request) => request.clone().json()));
}

async function openSheet() {
  fireEvent.click(await screen.findByRole("button", { name: "Badilisha bei" }));
  return screen.findByRole("dialog");
}

/** One box of one kipimo in the open Sheet: each kipimo's three boxes are a group named by the kipimo. */
function box(sheet: HTMLElement, unit: string, label: string): HTMLElement {
  return within(
    within(sheet).getByRole("group", { name: unit }),
  ).getByLabelText(label);
}

function type(element: HTMLElement, value: string) {
  fireEvent.change(element, { target: { value } });
}

const RETAIL = "Bei ya rejareja (TSh)";
const JUMLA = "Bei ya jumla (TSh)";
const FLOOR = "Bei ya chini kabisa (TSh)";

const save = (sheet: HTMLElement) =>
  fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

describe("Badilisha bei", () => {
  it("sets the bag and the kilo from Monday, and the page shows them under each", async () => {
    opened();
    answer("POST", PRICES, { status: 200, body: RAISED });

    const sheet = await openSheet();
    expect(
      within(sheet).getByRole("heading", {
        name: "Badilisha bei za Pumba ya mahindi",
      }),
    ).toBeTruthy();
    // The boxes start at today's prices, as whole shillings.
    expect((box(sheet, "Mfuko 50 kg", RETAIL) as HTMLInputElement).value).toBe(
      "65000",
    );
    type(within(sheet).getByLabelText("Kuanzia lini"), MONDAY);
    type(box(sheet, "Mfuko 50 kg", RETAIL), "68,000");
    type(box(sheet, "Mfuko 50 kg", JUMLA), "65000");
    type(box(sheet, "Mfuko 50 kg", FLOOR), "63000");
    type(box(sheet, "Kilo", RETAIL), "1450");
    type(within(sheet).getByLabelText("Sababu"), " Bei mpya ya msambazaji ");
    save(sheet);

    expect(
      await screen.findByText(
        "Bei mpya za Pumba ya mahindi zitaanza 07/01/2030.",
      ),
    ).toBeTruthy();
    const [body] = await posts();
    expect(body).toMatchObject({
      effective_from: MONDAY,
      note: "Bei mpya ya msambazaji",
      prices: [
        { unit: BAG.id, retail: "68000", jumla: "65000", floor: "63000" },
        { unit: KILO.id, retail: "1450", jumla: null, floor: null },
      ],
    });
    const prices = body?.prices as { price_id: unknown }[];
    expect(prices.every((row) => typeof row.price_id === "string")).toBe(true);
    // Today's prices stay; Monday's show under each kipimo.
    const units = screen.getByRole("region", { name: "Vipimo na bei za leo" });
    expect(
      within(units).getByText(/^Kuanzia 07\/01\/2030: .*68,000/),
    ).toBeTruthy();
    expect(
      within(units).getByText(/^Kuanzia 07\/01\/2030: .*1,450/),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("sends only the kipimo whose boxes changed", async () => {
    opened();
    answer("POST", PRICES, { status: 200, body: PUMBA });

    const sheet = await openSheet();
    type(box(sheet, "Kilo", RETAIL), "1450");
    save(sheet);

    await vi.waitFor(async () => expect(await posts()).toHaveLength(1));
    const [body] = await posts();
    expect(body?.prices).toEqual([
      expect.objectContaining({ unit: KILO.id, retail: "1450" }),
    ]);
  });

  it("says nothing changed, and sends nothing", async () => {
    opened();

    const sheet = await openSheet();
    save(sheet);

    expect(
      await within(sheet).findByText("Hujabadilisha bei yoyote."),
    ).toBeTruthy();
    expect(await posts()).toHaveLength(0);
  });

  it("says its own mistakes beside their boxes, and sends nothing", async () => {
    opened();

    const sheet = await openSheet();
    type(box(sheet, "Mfuko 50 kg", RETAIL), "");
    type(box(sheet, "Kilo", JUMLA), "elfu moja");
    type(within(sheet).getByLabelText("Kuanzia lini"), "");
    save(sheet);

    expect((await within(sheet).findAllByText("Jaza sehemu hii.")).length).toBe(
      2,
    );
    expect(
      within(sheet).getByText(
        "Bei ya jumla lazima iwe shilingi kamili, zaidi ya sifuri.",
      ),
    ).toBeTruthy();
    expect(await posts()).toHaveLength(0);
  });

  it("says the server's mistakes beside each kipimo's boxes and beside the day", async () => {
    opened();
    // Only the kilo is sent, so the server's `prices.0` is the kilo's, whatever its place on the page.
    answer(
      "POST",
      PRICES,
      refusal(
        400,
        "invalid",
        {},
        {
          "prices.0.floor": ["price.floor_above_retail"],
          effective_from: ["demo.prices_from_tomorrow"],
        },
      ),
    );

    const sheet = await openSheet();
    type(box(sheet, "Kilo", FLOOR), "1500");
    save(sheet);

    const floor = box(sheet, "Kilo", FLOOR);
    await vi.waitFor(() =>
      expect(floor.getAttribute("aria-invalid")).toBe("true"),
    );
    expect(
      within(within(sheet).getByRole("group", { name: "Kilo" })).getByText(
        "Bei ya chini kabisa haiwezi kuzidi bei ya rejareja.",
      ),
    ).toBeTruthy();
    expect(
      within(sheet).getByText(/^Kwenye demo, bei mpya ya bidhaa za mwanzo/),
    ).toBeTruthy();
    expect(
      box(sheet, "Mfuko 50 kg", FLOOR).getAttribute("aria-invalid"),
    ).not.toBe("true");
  });

  it("leaves a kipimo nobody typed in alone, its price to come too", async () => {
    // Monday's raise is on the page. Meneja picks Monday and changes only the kilo: the bag's boxes show Monday's
    // 68,000, and the bag is not sent, so the supplier's raise stays.
    opened(RAISED);
    answer("POST", PRICES, { status: 200, body: RAISED });

    const sheet = await openSheet();
    type(within(sheet).getByLabelText("Kuanzia lini"), MONDAY);
    expect((box(sheet, "Mfuko 50 kg", RETAIL) as HTMLInputElement).value).toBe(
      "68000",
    );
    type(box(sheet, "Kilo", RETAIL), "1500");
    save(sheet);

    await vi.waitFor(async () => expect(await posts()).toHaveLength(1));
    const [body] = await posts();
    expect(body?.prices).toEqual([
      expect.objectContaining({ unit: KILO.id, retail: "1500" }),
    ]);
  });

  it("shows the chosen day's prices in the boxes nobody typed in, and keeps what was typed", async () => {
    opened(RAISED);

    const sheet = await openSheet();
    type(box(sheet, "Kilo", RETAIL), "1500");
    type(within(sheet).getByLabelText("Kuanzia lini"), MONDAY);
    expect((box(sheet, "Mfuko 50 kg", RETAIL) as HTMLInputElement).value).toBe(
      "68000",
    );
    expect((box(sheet, "Mfuko 50 kg", JUMLA) as HTMLInputElement).value).toBe(
      "65000",
    );
    expect((box(sheet, "Kilo", RETAIL) as HTMLInputElement).value).toBe("1500");
    // Back to a day before Monday: today's again.
    type(within(sheet).getByLabelText("Kuanzia lini"), "2029-12-31");
    expect((box(sheet, "Mfuko 50 kg", RETAIL) as HTMLInputElement).value).toBe(
      "65000",
    );
  });

  it("takes a coming price back when today's numbers are typed for its day", async () => {
    // Monday's raise is on the page; Meneja picks Monday and types the bag's old prices on purpose: they differ from
    // what Monday would bring, so the bag is sent, and its row, written last, counts on Monday.
    opened(RAISED);
    answer("POST", PRICES, { status: 200, body: PUMBA });

    const sheet = await openSheet();
    type(within(sheet).getByLabelText("Kuanzia lini"), MONDAY);
    type(box(sheet, "Mfuko 50 kg", RETAIL), "65000");
    type(box(sheet, "Mfuko 50 kg", JUMLA), "62000");
    type(box(sheet, "Mfuko 50 kg", FLOOR), "60000");
    save(sheet);

    await vi.waitFor(async () => expect(await posts()).toHaveLength(1));
    const [body] = await posts();
    expect(body?.prices).toEqual([
      expect.objectContaining({
        unit: BAG.id,
        retail: "65000",
        jumla: "62000",
        floor: "60000",
      }),
    ]);
  });

  it("opens at a price that started since the page was read, as on a page left open overnight", async () => {
    // The page read yesterday: the bag's 68,000 was still to come, from a day that has started by now.
    opened({
      ...PUMBA,
      units: [
        {
          ...BAG,
          coming: [
            {
              effective_from: "2020-01-06",
              retail: "68000.00",
              jumla: "65000.00",
              floor: "63000.00",
            },
          ],
        },
        KILO,
      ],
    });

    const sheet = await openSheet();
    expect((box(sheet, "Mfuko 50 kg", RETAIL) as HTMLInputElement).value).toBe(
      "68000",
    );
  });

  it("sends the same ids for a try of the same boxes, and new ones once a box changed", async () => {
    opened();
    answer("POST", PRICES, refusal(500, "server_error"));

    const sheet = await openSheet();
    type(box(sheet, "Kilo", RETAIL), "1450");
    save(sheet);
    await within(sheet).findByRole("alert");
    save(sheet);
    await vi.waitFor(async () => expect(await posts()).toHaveLength(2));
    type(box(sheet, "Kilo", RETAIL), "1500");
    save(sheet);
    await vi.waitFor(async () => expect(await posts()).toHaveLength(3));

    const idOf = (body: Record<string, unknown> | undefined) =>
      (body?.prices as { price_id: string }[])[0]?.price_id;
    const [first, again, changed] = await posts();
    expect(idOf(again)).toBe(idOf(first));
    expect(idOf(changed)).not.toBe(idOf(first));
  });

  it("closes with the server's words when the product was stopped meanwhile", async () => {
    opened();
    answer("POST", PRICES, refusal(400, "product.archived"));

    const sheet = await openSheet();
    type(box(sheet, "Kilo", RETAIL), "1450");
    save(sheet);

    expect(
      await screen.findByText("Bidhaa hii haiuzwi tena. Irudishe kwanza."),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows no Badilisha bei to someone who may not, nor on a stopped product", async () => {
    opened(product({ may_change_prices: false }));
    expect(
      await screen.findByRole("region", { name: "Vipimo na bei za leo" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Badilisha bei" })).toBeNull();
  });

  it("shows no Badilisha bei on a stopped product", async () => {
    opened(product({ status: "archived", stopped_at: "2026-12-01T08:00:00Z" }));
    expect(
      await screen.findByRole("region", { name: "Vipimo na bei za leo" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Badilisha bei" })).toBeNull();
  });
});
