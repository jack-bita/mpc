// side-sheets.test.tsx — a product's sides on its page (CAT-11): Pande, Weka upande and each side's Badilisha, each a
// Sheet, and the page stays, with the line that says what happened (Jack: A, 17 Dec 2026).
//
//     Pande   Vyakula  Rafu 2 · Agiza ikifika kg 5  [Badilisha]           [Weka upande] → Dawa · Rafu 4 · 3
//             → "Pumba ya mahindi sasa inauzwa upande wa Dawa."
//     Badilisha Vyakula → Rafu 3 [Hifadhi] · [Ondoa upande huu] · switched off: Haiuzwi hapa, [Rudisha upande huu]
//
// And: a level that isn't a number is said beside its box, nothing sent; the last side's refusal points to Acha kuuza;
// someone else's change first closes the Sheet; who may not, and nowhere to put it, have no button; Ondoa on the last
// side the person sees sends them to Bidhaa with the line (Jack, CAT-11's review: B).
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { product, productRoute } from "@/test/products";
import { render } from "@/test/render";
import { router } from "@/test/router";

import { forgetNews, peekNews } from "./page-news";
import { ProductScreen } from "./product-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const SIDES_ROUTE = "/api/v1/catalog/product-sides/";
const MANAGER = whoIsHere([
  { side: DAWA, permissions: ["product.manage"] },
  { side: VYAKULA, permissions: ["product.manage"] },
]);

const PUMBA = product();
const VYAKULA_ROW = PUMBA.side_rows[0]!;
const ROW_ROUTE = `${SIDES_ROUTE}${VYAKULA_ROW.id}/`;
const CAN_GO_ON_DAWA = {
  ...PUMBA,
  sides_to_put_on: [{ id: DAWA.id, name: DAWA.name }],
};
const ON_BOTH = {
  ...PUMBA,
  side_rows: [
    {
      ...VYAKULA_ROW,
      id: "019a9000-0000-7000-8000-0000000000cc",
      side_id: DAWA.id,
      side_name: DAWA.name,
      shelf_label: "Rafu 4",
      reorder_level: "3.000",
    },
    VYAKULA_ROW,
  ],
};

function opened(body: typeof PUMBA = PUMBA) {
  forgetNews();
  answer("GET", ME, { status: 200, body: MANAGER });
  answer("GET", productRoute(body.id), { status: 200, body });
  render(<ProductScreen id={body.id} />);
}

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

/** Pande's rows, each as its parts joined. */
async function sideRows(): Promise<string[]> {
  const card = await screen.findByRole("region", { name: "Pande" });
  return within(card)
    .getAllByRole("listitem")
    .map((line) =>
      [...line.children]
        .map((part) => part.textContent ?? "")
        .filter((words) => words !== "")
        .join(" | "),
    );
}

async function openSheet(button: string) {
  fireEvent.click(await screen.findByRole("button", { name: button }));
  return screen.findByRole("dialog");
}

describe("Pande", () => {
  it("shows each side's shelf and when to buy more, with its Badilisha", async () => {
    opened(ON_BOTH);

    expect(await sideRows()).toEqual([
      "Dawa | Rafu 4 · Agiza ikifika kg 3 | Badilisha",
      "Vyakula | Rafu 2 · Agiza ikifika kg 5 | Badilisha",
    ]);
  });

  it("puts Pumba on Dawa, the one side offered picked already", async () => {
    opened(CAN_GO_ON_DAWA);
    answer("POST", SIDES_ROUTE, { status: 201, body: ON_BOTH });

    const sheet = await openSheet("Weka upande");
    fireEvent.change(within(sheet).getByLabelText("Rafu"), {
      target: { value: " Rafu 4 " },
    });
    fireEvent.change(within(sheet).getByLabelText("Agiza ikifika (kg)"), {
      target: { value: "3" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Weka upande" }));

    expect(
      await screen.findByText("Pumba ya mahindi sasa inauzwa upande wa Dawa."),
    ).toBeTruthy();
    const [body] = await sentTo("POST", SIDES_ROUTE);
    expect(body).toMatchObject({
      product: PUMBA.id,
      side: DAWA.id,
      shelf_label: "Rafu 4",
      reorder_level: "3",
    });
    expect(typeof body?.id).toBe("string");
  });

  it("says a level that isn't a number beside its box, and sends nothing", async () => {
    opened(CAN_GO_ON_DAWA);

    const sheet = await openSheet("Weka upande");
    fireEvent.change(within(sheet).getByLabelText("Agiza ikifika (kg)"), {
      target: { value: "tano" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Weka upande" }));

    expect(
      await within(sheet).findByText("Andika namba, kwa mfano 5 au 2.5."),
    ).toBeTruthy();
    expect(await sentTo("POST", SIDES_ROUTE)).toEqual([]);
  });

  it("moves Pumba to Rafu 3 on Vyakula by the version the page read", async () => {
    opened();
    answer("PATCH", ROW_ROUTE, { status: 200, body: PUMBA });

    const sheet = await openSheet("Badilisha Vyakula");
    // The level as a person types it, never "5.000".
    expect(
      (within(sheet).getByLabelText("Agiza ikifika (kg)") as HTMLInputElement)
        .value,
    ).toBe("5");
    fireEvent.change(within(sheet).getByLabelText("Rafu"), {
      target: { value: "Rafu 3" },
    });
    fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

    expect(
      await screen.findByText(
        "Pumba ya mahindi: upande wa Vyakula umebadilishwa.",
      ),
    ).toBeTruthy();
    expect(await sentTo("PATCH", ROW_ROUTE)).toEqual([
      {
        version: 1,
        sold_here: true,
        shelf_label: "Rafu 3",
        reorder_level: "5",
        reorder_qty: null,
      },
    ]);
  });

  it("keeps the last side on, in words that point to Acha kuuza", async () => {
    opened();
    answer(
      "PATCH",
      ROW_ROUTE,
      refusal(400, "invalid", {}, { sold_here: ["product.last_side"] }),
    );

    const sheet = await openSheet("Badilisha Vyakula");
    fireEvent.click(
      within(sheet).getByRole("button", { name: "Ondoa upande huu" }),
    );

    expect(
      await within(sheet).findByText(
        "Bidhaa lazima iuzwe angalau upande mmoja. Ikiwa haitauzwa tena, tumia Acha kuuza.",
      ),
    ).toBeTruthy();
    expect((await sentTo("PATCH", ROW_ROUTE))[0]).toMatchObject({
      sold_here: false,
    });
  });

  it("shows a side switched off as Haiuzwi hapa, and switches it on again", async () => {
    const off = {
      ...ON_BOTH,
      side_rows: [{ ...ON_BOTH.side_rows[0]!, sold_here: false }, VYAKULA_ROW],
    };
    opened(off);
    const route = `${SIDES_ROUTE}${off.side_rows[0]!.id}/`;
    answer("PATCH", route, { status: 200, body: ON_BOTH });

    expect((await sideRows())[0]).toBe("Dawa | Haiuzwi hapa | Badilisha");
    const sheet = await openSheet("Badilisha Dawa");
    expect(
      within(sheet).queryByRole("button", { name: "Ondoa upande huu" }),
    ).toBeNull();
    fireEvent.click(
      within(sheet).getByRole("button", { name: "Rudisha upande huu" }),
    );

    expect(
      await screen.findByText("Pumba ya mahindi inauzwa tena upande wa Dawa."),
    ).toBeTruthy();
    expect((await sentTo("PATCH", route))[0]).toMatchObject({
      sold_here: true,
    });
  });

  it("sends to Bidhaa, with the line, once the product is on none of the person's sides", async () => {
    // An Order writer on Vyakula alone takes the lick off Vyakula; Dawa, which they don't see, still sells it, so the
    // answer holds their row switched off and no longer theirs, and the product's page is no longer theirs either.
    forgetNews();
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([{ side: VYAKULA, permissions: ["product.manage"] }]),
    });
    answer("GET", productRoute(PUMBA.id), { status: 200, body: PUMBA });
    answer("PATCH", ROW_ROUTE, {
      status: 200,
      body: {
        ...PUMBA,
        sides: [],
        side_rows: [{ ...VYAKULA_ROW, sold_here: false, may_change: false }],
      },
    });
    render(<ProductScreen id={PUMBA.id} />);

    const sheet = await openSheet("Badilisha Vyakula");
    fireEvent.click(
      within(sheet).getByRole("button", { name: "Ondoa upande huu" }),
    );

    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith("/products/"),
    );
    expect(peekNews()).toEqual({
      product: null,
      sentence: "Pumba ya mahindi haiuzwi tena upande wa Vyakula.",
    });
  });

  it("closes with the server's words when someone changed it first", async () => {
    opened();
    answer("PATCH", ROW_ROUTE, refusal(409, "version_conflict"));

    const sheet = await openSheet("Badilisha Vyakula");
    fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

    expect(
      await screen.findByText(
        "Mtu mwingine amebadilisha hiki wakati huo huo. Fungua upya, kisha ujaribu tena.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("has no Badilisha where the server says may not, and no Weka upande with nowhere to put it", async () => {
    opened({
      ...PUMBA,
      side_rows: [{ ...VYAKULA_ROW, may_change: false }],
    });

    expect(await sideRows()).toEqual(["Vyakula | Rafu 2 · Agiza ikifika kg 5"]);
    expect(screen.queryByRole("button", { name: "Weka upande" })).toBeNull();
  });
});
