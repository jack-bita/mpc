// buying-price.test.tsx — Bei ya kununua, a card of its own on a product's page (CAT-5, Jack: a separate card, 18 Dec
// 2026), shown only to whoever the server sends a buying price, with its own Sheet.
//
//     Pumba:   Bei ya kununua                                  [Badilisha]
//                TSh 1,100 kwa kg
//                Kuanzia 07/01/2030: TSh 1,180 kwa kg
//              Badilisha → Sheet: Kuanzia lini 07/01/2030 · Bei kwa kg (TSh) 1180
//              → "Bei ya kununua ya Pumba ya mahindi itaanza 07/01/2030."
//
// And: no card for someone the server sends none (null: no cost.view); a product with none yet says so; the Sheet's own
// checks beside its box, nothing sent; the server's beside its box; the same box tried again sends the same id; a
// product stopped meanwhile closes the Sheet; no Badilisha for someone without both keys, nor on a stopped product.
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
const OWNER = whoIsHere([
  { side: DAWA, permissions: ["price.change", "cost.view"] },
  { side: VYAKULA, permissions: ["price.change", "cost.view"] },
]);

const TODAY = "2026-12-18";
const MONDAY = "2030-01-07";
// Pumba as the owner reads it: 1,100 a kg today, nothing to come, and the card's Badilisha.
const PUMBA = product({
  buying: { today: { effective_from: TODAY, cost: "1100.00" }, coming: [] },
  may_set_cost: true,
});
const COST = `${productRoute(PUMBA.id)}cost/`;
const RAISED = {
  ...PUMBA,
  buying: {
    today: { effective_from: TODAY, cost: "1100.00" },
    coming: [{ effective_from: MONDAY, cost: "1180.00" }],
  },
};

function opened(body: typeof PUMBA = PUMBA) {
  forgetNews();
  answer("GET", ME, { status: 200, body: OWNER });
  answer("GET", productRoute(body.id), { status: 200, body });
  render(<ProductScreen id={body.id} />);
}

/** What the page sent to the buying price's route: their bodies, in order. */
async function posts(): Promise<Record<string, unknown>[]> {
  const found = sent.filter(
    (request) =>
      request.method === "POST" && new URL(request.url).pathname === COST,
  );
  return Promise.all(found.map((request) => request.clone().json()));
}

const card = () => screen.findByRole("region", { name: "Bei ya kununua" });

async function openSheet() {
  fireEvent.click(
    within(await card()).getByRole("button", { name: "Badilisha" }),
  );
  return screen.findByRole("dialog");
}

function type(sheet: HTMLElement, label: string, value: string) {
  fireEvent.change(within(sheet).getByLabelText(label), {
    target: { value },
  });
}

const save = (sheet: HTMLElement) =>
  fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

describe("Bei ya kununua", () => {
  it("shows today's buying price and those to come", async () => {
    opened(RAISED);
    const shown = await card();
    expect(within(shown).getByText("TSh 1,100 kwa kg")).toBeTruthy();
    expect(
      within(shown).getByText("Kuanzia 07/01/2030: TSh 1,180 kwa kg"),
    ).toBeTruthy();
  });

  it("shows no card to someone the server sends no buying price", async () => {
    opened(product());
    expect(
      await screen.findByRole("region", { name: "Vipimo na bei za leo" }),
    ).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Bei ya kununua" })).toBeNull();
  });

  it("says when there is none yet", async () => {
    opened({ ...PUMBA, buying: { today: null, coming: [] } });
    expect(
      within(await card()).getByText("Bado haina bei ya kununua."),
    ).toBeTruthy();
  });

  it("sets the buying price from Monday, and the card shows it", async () => {
    opened();
    answer("POST", COST, { status: 200, body: RAISED });

    const sheet = await openSheet();
    expect(
      within(sheet).getByRole("heading", {
        name: "Badilisha bei ya kununua ya Pumba ya mahindi",
      }),
    ).toBeTruthy();
    type(sheet, "Kuanzia lini", MONDAY);
    type(sheet, "Bei kwa kg (TSh)", "1,180");
    save(sheet);

    expect(
      await screen.findByText(
        "Bei ya kununua ya Pumba ya mahindi itaanza 07/01/2030.",
      ),
    ).toBeTruthy();
    const [body] = await posts();
    expect(body).toMatchObject({ cost: "1180", effective_from: MONDAY });
    expect(typeof body?.id).toBe("string");
    expect(
      within(await card()).getByText("Kuanzia 07/01/2030: TSh 1,180 kwa kg"),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says its own mistakes beside their boxes, and sends nothing", async () => {
    opened();

    const sheet = await openSheet();
    save(sheet);
    expect(await within(sheet).findByText("Jaza sehemu hii.")).toBeTruthy();
    type(sheet, "Bei kwa kg (TSh)", "1100.50");
    save(sheet);
    expect(
      await within(sheet).findByText(
        "Bei ya kununulia lazima iwe shilingi kamili, zaidi ya sifuri.",
      ),
    ).toBeTruthy();
    expect(await posts()).toHaveLength(0);
  });

  it("says the server's mistakes beside their boxes", async () => {
    opened();
    answer(
      "POST",
      COST,
      refusal(
        400,
        "invalid",
        {},
        { effective_from: ["demo.prices_from_tomorrow"] },
      ),
    );

    const sheet = await openSheet();
    type(sheet, "Bei kwa kg (TSh)", "1180");
    save(sheet);

    expect(
      await within(sheet).findByText(/^Kwenye demo, bei mpya ya bidhaa/),
    ).toBeTruthy();
    expect(
      within(sheet).getByLabelText("Kuanzia lini").getAttribute("aria-invalid"),
    ).toBe("true");
  });

  it("sends the same id for a try of the same boxes, and a new one once a box changed", async () => {
    opened();
    answer("POST", COST, refusal(500, "server_error"));

    const sheet = await openSheet();
    type(sheet, "Bei kwa kg (TSh)", "1180");
    save(sheet);
    await within(sheet).findByRole("alert");
    save(sheet);
    await vi.waitFor(async () => expect(await posts()).toHaveLength(2));
    type(sheet, "Bei kwa kg (TSh)", "1200");
    save(sheet);
    await vi.waitFor(async () => expect(await posts()).toHaveLength(3));

    const [first, again, changed] = await posts();
    expect(again?.id).toBe(first?.id);
    expect(changed?.id).not.toBe(first?.id);
  });

  it("closes with the server's words when the product was stopped meanwhile", async () => {
    opened();
    answer("POST", COST, refusal(400, "product.archived"));

    const sheet = await openSheet();
    type(sheet, "Bei kwa kg (TSh)", "1180");
    save(sheet);

    expect(
      await screen.findByText("Bidhaa hii haiuzwi tena. Irudishe kwanza."),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows no Badilisha to someone without both keys", async () => {
    opened({ ...PUMBA, may_set_cost: false });
    expect(
      within(await card()).queryByRole("button", { name: "Badilisha" }),
    ).toBeNull();
  });

  it("shows no Badilisha on a stopped product", async () => {
    opened({
      ...PUMBA,
      status: "archived",
      stopped_at: "2026-12-01T08:00:00Z",
    });
    expect(
      within(await card()).queryByRole("button", { name: "Badilisha" }),
    ).toBeNull();
  });
});
