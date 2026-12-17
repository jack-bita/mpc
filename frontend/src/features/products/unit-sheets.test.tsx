// unit-sheets.test.tsx — Ongeza kipimo on a product's page (CAT-11): a Sheet with one kipimo's boxes and its prices
// from today, saved together, and the page stays, with the line that says what happened (Jack: A, 17 Dec 2026).
//
//     Pumba:   Vipimo na bei za leo [Ongeza kipimo] → Sheet: Kilo · kilo / kilo · 1 · ☑ mzani · 700
//              → "Kilo kimeongezwa kwenye Pumba ya mahindi." · the kilo on the page
//
// And: the Sheet's own checks beside their boxes, nothing sent; the server's beside their boxes; the same boxes tried
// again send the same ids; a product stopped meanwhile closes the Sheet with the server's words; the demo's refusal
// shows inside the Sheet; who may not, or a stopped product, has no button.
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
const UNITS = "/api/v1/catalog/units/";
const MANAGER = whoIsHere([
  { side: DAWA, permissions: ["product.manage", "price.change"] },
  { side: VYAKULA, permissions: ["product.manage", "price.change"] },
]);

// Pumba with its bag alone: the kilo is what is added here.
const PUMBA = product();
const BAG_ONLY = { ...PUMBA, units: PUMBA.units.slice(0, 1) };
const KILO_ADDED = {
  ...PUMBA,
  units: [
    ...BAG_ONLY.units,
    {
      id: "019a9000-0000-7000-8000-0000000000aa",
      version: 1,
      name: "Kilo",
      word_one: "kilo",
      word_many: "kilo",
      factor: "1.000",
      is_weighed: true,
      is_default: false,
      retail: "700.00",
      jumla: null,
      floor: null,
    },
  ],
};

function opened(body: typeof PUMBA = BAG_ONLY) {
  forgetNews();
  answer("GET", ME, { status: 200, body: MANAGER });
  answer("GET", productRoute(body.id), { status: 200, body });
  render(<ProductScreen id={body.id} />);
}

/** What the page sent to the units' route: their bodies, in order. */
async function posts(): Promise<Record<string, unknown>[]> {
  const found = sent.filter(
    (request) =>
      request.method === "POST" && new URL(request.url).pathname === UNITS,
  );
  return Promise.all(found.map((request) => request.clone().json()));
}

async function openSheet() {
  fireEvent.click(await screen.findByRole("button", { name: "Ongeza kipimo" }));
  return screen.findByRole("dialog");
}

/** The kilo, typed in the open Sheet. */
function typeKilo(sheet: HTMLElement) {
  const box = (label: string) => within(sheet).getByLabelText(label);
  fireEvent.change(box("Jina la kipimo"), { target: { value: " Kilo " } });
  fireEvent.change(box("Neno kwa kimoja"), { target: { value: "kilo" } });
  fireEvent.change(box("Neno kwa vingi"), { target: { value: "kilo" } });
  fireEvent.change(box("Kimoja ni kg"), { target: { value: "1" } });
  fireEvent.click(
    within(sheet).getByRole("checkbox", { name: "Kinapimwa kwenye mzani" }),
  );
  fireEvent.change(box("Bei ya rejareja (TSh)"), { target: { value: "700" } });
}

const add = (sheet: HTMLElement) =>
  fireEvent.click(within(sheet).getByRole("button", { name: "Ongeza kipimo" }));

describe("Ongeza kipimo", () => {
  it("adds the kilo with today's price, and the page shows it with the line", async () => {
    opened();
    answer("POST", UNITS, { status: 201, body: KILO_ADDED });

    const sheet = await openSheet();
    expect(
      within(sheet).getByRole("heading", {
        name: "Kipimo kipya cha Pumba ya mahindi",
      }),
    ).toBeTruthy();
    typeKilo(sheet);
    add(sheet);

    expect(
      await screen.findByText("Kilo kimeongezwa kwenye Pumba ya mahindi."),
    ).toBeTruthy();
    const [body] = await posts();
    expect(body).toMatchObject({
      product: PUMBA.id,
      name: "Kilo",
      word_one: "kilo",
      word_many: "kilo",
      factor: "1",
      is_weighed: true,
      retail: "700",
      jumla: null,
      floor: null,
    });
    expect(typeof body?.id).toBe("string");
    expect(typeof body?.price_id).toBe("string");
    const units = screen.getByRole("region", { name: "Vipimo na bei za leo" });
    expect(within(units).getByText("Kilo")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says its own mistakes beside their boxes, and sends nothing", async () => {
    opened();

    const sheet = await openSheet();
    add(sheet);

    expect((await within(sheet).findAllByText("Jaza sehemu hii.")).length).toBe(
      2,
    );
    expect(
      within(sheet).getAllByText(
        "Andika neno la kuhesabu, kwa mfano mfuko na mifuko.",
      ),
    ).toHaveLength(2);
    expect(await posts()).toEqual([]);
  });

  it("says the server's mistakes beside their boxes", async () => {
    opened();
    answer(
      "POST",
      UNITS,
      refusal(
        400,
        "invalid",
        {},
        {
          name: ["selling_unit.name_taken"],
          floor: ["price.floor_above_retail"],
        },
      ),
    );

    const sheet = await openSheet();
    typeKilo(sheet);
    add(sheet);

    expect(
      await within(sheet).findByText(
        "Kipimo kingine cha bidhaa hii tayari kina jina hili.",
      ),
    ).toBeTruthy();
    expect(
      within(sheet).getByText(
        "Bei ya chini kabisa haiwezi kuzidi bei ya rejareja.",
      ),
    ).toBeTruthy();
  });

  it("sends the same ids for a try of the same boxes, and new ones once a box changed", async () => {
    opened();
    answer("POST", UNITS, refusal(500, "server_error"));

    const sheet = await openSheet();
    typeKilo(sheet);
    add(sheet);
    await within(sheet).findByRole("alert");
    add(sheet);
    await vi.waitFor(async () => expect(await posts()).toHaveLength(2));
    fireEvent.change(within(sheet).getByLabelText("Bei ya rejareja (TSh)"), {
      target: { value: "750" },
    });
    add(sheet);
    await vi.waitFor(async () => expect(await posts()).toHaveLength(3));

    const [first, again, changed] = await posts();
    expect(again?.id).toBe(first?.id);
    expect(again?.price_id).toBe(first?.price_id);
    expect(changed?.id).not.toBe(first?.id);
  });

  it("closes with the server's words when the product was stopped meanwhile", async () => {
    opened();
    answer("POST", UNITS, refusal(400, "product.archived"));

    const sheet = await openSheet();
    typeKilo(sheet);
    add(sheet);

    expect(
      await screen.findByText("Bidhaa hii haiuzwi tena. Irudishe kwanza."),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows the demo's refusal inside the Sheet", async () => {
    opened();
    answer("POST", UNITS, refusal(400, "demo.products_fixed"));

    const sheet = await openSheet();
    typeKilo(sheet);
    add(sheet);

    expect(
      await within(sheet).findByText(/bidhaa za mwanzo hazibadilishwi/),
    ).toBeTruthy();
  });

  it("has no button for someone the server says may not", async () => {
    opened({ ...BAG_ONLY, may_add_unit: false });
    await screen.findByRole("region", { name: "Vipimo na bei za leo" });
    expect(screen.queryByRole("button", { name: "Ongeza kipimo" })).toBeNull();
  });

  it("has no button on a stopped product", async () => {
    opened({ ...BAG_ONLY, status: "archived" });
    await screen.findByRole("region", { name: "Vipimo na bei za leo" });
    expect(screen.queryByRole("button", { name: "Ongeza kipimo" })).toBeNull();
  });
});
