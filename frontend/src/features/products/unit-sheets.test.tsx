// unit-sheets.test.tsx — a product's vipimo on its page (CAT-11), each in a Sheet, and the page stays, with the line
// that says what happened (Jack: A, 17 Dec 2026). Ongeza kipimo: one kipimo's boxes and its prices from today, saved
// together. A kipimo's Badilisha: its words, Fanya cha kwanza, Acha kipimo hiki, and Rudisha for a stopped one.
//
//     Pumba:   Vipimo na bei za leo [Ongeza kipimo] → Sheet: Kilo · kilo / kilo · 1 · ☑ mzani · 700
//              → "Kipimo Kilo kimeongezwa kwenye Pumba ya mahindi." · the kilo on the page
//
// And: the Sheet's own checks beside their boxes, nothing sent; the server's beside their boxes; the same boxes tried
// again send the same ids; a product stopped meanwhile closes the Sheet with the server's words; the demo's refusal
// shows inside the Sheet; who may not, or a stopped product, has no button. A kipimo's Badilisha sends the version it
// opened on; the first pick has neither Fanya cha kwanza nor Acha; Fanya cha kwanza waits while a box was typed into;
// a page read meanwhile leaves its buttons as they opened.
import { fireEvent, screen, within } from "@testing-library/react";
import { focusManager } from "@tanstack/react-query";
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
      coming: [],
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
      await screen.findByText(
        "Kipimo Kilo kimeongezwa kwenye Pumba ya mahindi.",
      ),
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

// --- A kipimo's Badilisha (CAT-11): its words, Fanya cha kwanza, Acha kipimo hiki, and Rudisha for a stopped one

const KILO = PUMBA.units[1]!;
const KILO_ROUTE = `${UNITS}${KILO.id}/`;
const MAKE_FIRST = `${KILO_ROUTE}make-default/`;
const NDOO = {
  ...KILO,
  id: "019a9000-0000-7000-8000-0000000000bb",
  version: 2,
  name: "Ndoo 20 kg",
  word_one: "ndoo",
  word_many: "ndoo",
  factor: "20.000",
  is_weighed: false,
  retail: "14000.00",
};
const WITH_NDOO_STOPPED = { ...PUMBA, stopped_units: [NDOO] };

/** What the page sent to `route` by `method`: their bodies, in order. */
async function sentTo(
  method: string,
  route: string,
): Promise<Record<string, unknown>[]> {
  const found = sent.filter(
    (request) =>
      request.method === method && new URL(request.url).pathname === route,
  );
  return Promise.all(found.map((request) => request.clone().json()));
}

async function openChange(unit: string) {
  fireEvent.click(
    await screen.findByRole("button", { name: `Badilisha ${unit}` }),
  );
  return screen.findByRole("dialog");
}

describe("a kipimo's Badilisha", () => {
  it("renames the kilo by the version the page read, and says so", async () => {
    opened(PUMBA);
    answer("PATCH", KILO_ROUTE, {
      status: 200,
      body: {
        ...PUMBA,
        units: [PUMBA.units[0]!, { ...KILO, name: "Kilo 1", version: 2 }],
      },
    });

    const sheet = await openChange("Kilo");
    expect(
      within(sheet).getByRole("heading", { name: "Badilisha Kilo" }),
    ).toBeTruthy();
    // Its size in words, never a box: a wrong size is a new kipimo (P1).
    expect(within(sheet).getByText("Kimoja ni kg 1")).toBeTruthy();
    fireEvent.change(within(sheet).getByLabelText("Jina la kipimo"), {
      target: { value: " Kilo 1 " },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

    expect(
      await screen.findByText("Kipimo Kilo 1 kimebadilishwa."),
    ).toBeTruthy();
    expect(await sentTo("PATCH", KILO_ROUTE)).toEqual([
      {
        version: 1,
        name: "Kilo 1",
        word_one: "kilo",
        word_many: "kilo",
        is_weighed: true,
        status: "active",
      },
    ]);
  });

  it("makes the kilo the counter's first pick", async () => {
    opened(PUMBA);
    answer("POST", MAKE_FIRST, { status: 200, body: PUMBA });

    const sheet = await openChange("Kilo");
    fireEvent.click(
      within(sheet).getByRole("button", { name: "Fanya cha kwanza" }),
    );

    expect(
      await screen.findByText(
        "Kipimo Kilo sasa ndicho kaunta inachagua kwanza.",
      ),
    ).toBeTruthy();
    expect(await sentTo("POST", MAKE_FIRST)).toEqual([{ version: 1 }]);
  });

  it("holds Fanya cha kwanza while a box was typed into, and says to save first", async () => {
    // Fanya cha kwanza sends the version alone: a rename typed meanwhile would close the Sheet unsaved (CAT-11's review).
    opened(PUMBA);

    const sheet = await openChange("Kilo");
    const first = within(sheet).getByRole("button", {
      name: "Fanya cha kwanza",
    });
    fireEvent.change(within(sheet).getByLabelText("Jina la kipimo"), {
      target: { value: "Kilo moja" },
    });

    expect(first.hasAttribute("disabled")).toBe(true);
    expect(first.getAttribute("aria-describedby")).toBe(
      within(sheet).getByText(
        "Hifadhi kwanza ulichobadilisha, kisha ubonyeze Fanya cha kwanza.",
      ).id,
    );
    // Typed back as it was, it is free again.
    fireEvent.change(within(sheet).getByLabelText("Jina la kipimo"), {
      target: { value: "Kilo" },
    });
    expect(first.hasAttribute("disabled")).toBe(false);
  });

  it("keeps Hifadhi while the page reads the kilo stopped by someone else meanwhile", async () => {
    // The Sheet opened on an active kilo; a new read of the page then finds it stopped. Its button stays Hifadhi, never
    // Rudisha under the person's fingers: the server says the version changed (CAT-11's review).
    opened(PUMBA);
    const sheet = await openChange("Kilo");
    answer("GET", productRoute(PUMBA.id), {
      status: 200,
      body: {
        ...PUMBA,
        units: [PUMBA.units[0]!],
        stopped_units: [{ ...KILO, version: 2 }],
      },
    });

    focusManager.setFocused(false);
    focusManager.setFocused(true);

    // Behind the open Sheet the page is hidden from a screen reader, so it is looked for with hidden: true.
    await screen.findByRole("heading", { name: "Vilivyoachwa", hidden: true });
    expect(within(sheet).getByRole("button", { name: "Hifadhi" })).toBeTruthy();
    expect(within(sheet).queryByRole("button", { name: "Rudisha" })).toBeNull();
    focusManager.setFocused(undefined);
  });

  it("stops the kilo, which then shows under Vilivyoachwa", async () => {
    opened(PUMBA);
    answer("PATCH", KILO_ROUTE, {
      status: 200,
      body: {
        ...PUMBA,
        units: [PUMBA.units[0]!],
        stopped_units: [{ ...KILO, version: 2 }],
      },
    });

    const sheet = await openChange("Kilo");
    fireEvent.click(
      within(sheet).getByRole("button", { name: "Acha kipimo hiki" }),
    );

    expect(await screen.findByText("Kipimo Kilo hakiuzwi tena.")).toBeTruthy();
    expect((await sentTo("PATCH", KILO_ROUTE))[0]).toMatchObject({
      status: "archived",
    });
    expect(screen.getByRole("heading", { name: "Vilivyoachwa" })).toBeTruthy();
  });

  it("offers neither Fanya cha kwanza nor Acha kipimo hiki for the first pick, and says why", async () => {
    opened(PUMBA);

    const sheet = await openChange("Mfuko 50 kg");

    expect(
      within(sheet).getByText(
        "Hiki ndicho kaunta inachagua kwanza. Ili kukiacha, fanya kipimo kingine kiwe cha kwanza.",
      ),
    ).toBeTruthy();
    expect(
      within(sheet).queryByRole("button", { name: "Fanya cha kwanza" }),
    ).toBeNull();
    expect(
      within(sheet).queryByRole("button", { name: "Acha kipimo hiki" }),
    ).toBeNull();
  });

  it("brings a stopped kipimo back with Rudisha", async () => {
    opened(WITH_NDOO_STOPPED);
    const route = `${UNITS}${NDOO.id}/`;
    answer("PATCH", route, { status: 200, body: PUMBA });

    const sheet = await openChange("Ndoo 20 kg");
    fireEvent.click(within(sheet).getByRole("button", { name: "Rudisha" }));

    expect(
      await screen.findByText("Kipimo Ndoo 20 kg kinauzwa tena."),
    ).toBeTruthy();
    expect((await sentTo("PATCH", route))[0]).toMatchObject({
      version: 2,
      status: "active",
    });
  });

  it("closes with the server's words when someone changed it first", async () => {
    opened(PUMBA);
    answer("PATCH", KILO_ROUTE, refusal(409, "version_conflict"));

    const sheet = await openChange("Kilo");
    fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

    expect(
      await screen.findByText(
        "Mtu mwingine amebadilisha hiki wakati huo huo. Fungua upya, kisha ujaribu tena.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says a blank name beside its box, and sends nothing", async () => {
    opened(PUMBA);

    const sheet = await openChange("Kilo");
    fireEvent.change(within(sheet).getByLabelText("Jina la kipimo"), {
      target: { value: "  " },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

    expect(
      await within(sheet).findByText(
        "Andika jina la kipimo, kwa mfano Mfuko 50 kg.",
      ),
    ).toBeTruthy();
    expect(await sentTo("PATCH", KILO_ROUTE)).toEqual([]);
  });

  it("has no Badilisha on a kipimo for someone the server says may not", async () => {
    opened({ ...WITH_NDOO_STOPPED, may_change: false });
    const units = await screen.findByRole("region", {
      name: "Vipimo na bei za leo",
    });
    // Inside the vipimo's card only: a side's row has a Badilisha of its own, by its own may_change (side-sheets.tsx).
    // A kipimo's, "Badilisha Kilo"; never Badilisha bei, which asks may_change_prices (CAT-5, price-sheet.test.tsx).
    expect(
      within(units).queryByRole("button", { name: /^Badilisha (?!bei$)/ }),
    ).toBeNull();
    // The stopped ones still show, as anyone who sees the product may know them.
    expect(screen.getByText("Ndoo 20 kg")).toBeTruthy();
  });
});
