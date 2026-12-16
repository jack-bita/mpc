// product-status.test.tsx — Acha kuuza and Rudisha on a product's page (CAT-9): each a Sheet that asks why, and the page
// stays, with the line that says what happened (Jack: A, 16 Dec 2026), so a wrong tap is undone on the same page.
//
//     Pumba, sold:     [Acha kuuza] → Sheet: Sababu [Msambazaji ameacha] [Ghairi] [Acha kuuza]
//                      → "Pumba ya mahindi haiuzwi tena." · Haiuzwi tena · Tangu 16/12/2026 · Sababu … · [Rudisha]
//     Pumba, stopped:  [Rudisha] → Sheet: Sababu [Imerudi sokoni] → "Pumba ya mahindi inauzwa tena." · [Badilisha]
//
// And: no reason is said beside Sababu and nothing is sent; a name taken since says what to do; someone else's change
// first closes the sheet with the server's words; the demo's refusal shows inside the sheet; who may not sees neither.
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
  { side: DAWA, permissions: ["product.manage"] },
  { side: VYAKULA, permissions: ["product.manage"] },
]);

const PUMBA = product({ version: 2 });
const STOPPED = product({
  version: 3,
  status: "archived",
  // 16 Dec 2026, 08:30 in Arusha.
  stopped_at: "2026-12-16T05:30:00Z",
  stopped_reason: "Msambazaji ameacha",
});
const ARCHIVE = `${productRoute(PUMBA.id)}archive/`;
const BRING_BACK = `${productRoute(PUMBA.id)}bring-back/`;

function opened(body = PUMBA) {
  forgetNews();
  answer("GET", ME, { status: 200, body: MANAGER });
  answer("GET", productRoute(body.id), { status: 200, body });
  render(<ProductScreen id={body.id} />);
}

/** What the page sent to `route`: their bodies, in order. */
async function posts(route: string): Promise<Record<string, unknown>[]> {
  const found = sent.filter(
    (request) =>
      request.method === "POST" && new URL(request.url).pathname === route,
  );
  return Promise.all(found.map((request) => request.clone().json()));
}

/** The open sheet. */
const sheet = () => screen.getByRole("dialog");

async function openSheet(button: string) {
  fireEvent.click(await screen.findByRole("button", { name: button }));
  return screen.findByRole("dialog");
}

describe("Acha kuuza and Rudisha", () => {
  it("stops Pumba with why, and the page says so, with Rudisha under its stop", async () => {
    opened();
    answer("POST", ARCHIVE, { status: 200, body: STOPPED });

    const open = await openSheet("Acha kuuza");
    expect(
      within(open).getByRole("heading", {
        name: "Acha kuuza Pumba ya mahindi?",
      }),
    ).toBeTruthy();
    fireEvent.change(within(open).getByLabelText("Sababu"), {
      target: { value: "  Msambazaji ameacha " },
    });
    fireEvent.click(within(open).getByRole("button", { name: "Acha kuuza" }));

    expect(
      await screen.findByText("Pumba ya mahindi haiuzwi tena."),
    ).toBeTruthy();
    expect(await posts(ARCHIVE)).toEqual([
      { version: 2, reason: "Msambazaji ameacha" },
    ]);
    const stop = screen.getByRole("region", { name: "Haiuzwi tena" });
    expect(within(stop).getByText("16/12/2026")).toBeTruthy();
    expect(within(stop).getByText("Msambazaji ameacha")).toBeTruthy();
    expect(within(stop).getByRole("button", { name: "Rudisha" })).toBeTruthy();
    // Stopped: nothing to change until it is back.
    expect(screen.queryByRole("link", { name: "Badilisha" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Acha kuuza" })).toBeNull();
  });

  it("brings Pumba back with why, and the page says so, with Badilisha again", async () => {
    opened(STOPPED);
    answer("POST", BRING_BACK, {
      status: 200,
      body: product({ version: 4 }),
    });

    const open = await openSheet("Rudisha");
    expect(
      within(open).getByRole("heading", { name: "Rudisha Pumba ya mahindi?" }),
    ).toBeTruthy();
    fireEvent.change(within(open).getByLabelText("Sababu"), {
      target: { value: "Imerudi sokoni" },
    });
    fireEvent.click(within(open).getByRole("button", { name: "Rudisha" }));

    expect(
      await screen.findByText("Pumba ya mahindi inauzwa tena."),
    ).toBeTruthy();
    expect(await posts(BRING_BACK)).toEqual([
      { version: 3, reason: "Imerudi sokoni" },
    ]);
    expect(screen.queryByRole("region", { name: "Haiuzwi tena" })).toBeNull();
    expect(screen.getByRole("link", { name: "Badilisha" })).toBeTruthy();
  });

  it("says no reason beside Sababu, and sends nothing", async () => {
    opened();

    const open = await openSheet("Acha kuuza");
    fireEvent.click(within(open).getByRole("button", { name: "Acha kuuza" }));

    expect(await within(open).findByText("Andika sababu.")).toBeTruthy();
    expect(await posts(ARCHIVE)).toEqual([]);
  });

  it("says what to do when another product took the name since", async () => {
    opened(STOPPED);
    answer(
      "POST",
      BRING_BACK,
      refusal(400, "invalid", {}, { name: ["product.name_taken"] }),
    );

    const open = await openSheet("Rudisha");
    fireEvent.change(within(open).getByLabelText("Sababu"), {
      target: { value: "Imerudi sokoni" },
    });
    fireEvent.click(within(open).getByRole("button", { name: "Rudisha" }));

    expect(
      await within(open).findByText(
        "Bidhaa nyingine inayouzwa sasa ina jina hili. Ibadilishe jina kwanza, kisha urudishe hii.",
      ),
    ).toBeTruthy();
  });

  it("closes the sheet with the server's words when someone else changed Pumba first", async () => {
    opened();
    answer("POST", ARCHIVE, refusal(409, "version_conflict"));

    const open = await openSheet("Acha kuuza");
    fireEvent.change(within(open).getByLabelText("Sababu"), {
      target: { value: "Msambazaji ameacha" },
    });
    fireEvent.click(within(open).getByRole("button", { name: "Acha kuuza" }));

    expect(
      await screen.findByText(
        "Mtu mwingine amebadilisha hiki wakati huo huo. Fungua upya, kisha ujaribu tena.",
      ),
    ).toBeTruthy();
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("shows the demo's refusal inside the sheet", async () => {
    opened();
    answer("POST", ARCHIVE, refusal(400, "demo.products_fixed"));

    const open = await openSheet("Acha kuuza");
    fireEvent.change(within(open).getByLabelText("Sababu"), {
      target: { value: "Najaribu" },
    });
    fireEvent.click(within(open).getByRole("button", { name: "Acha kuuza" }));

    expect(
      await within(open).findByText(
        /Kwenye demo, bidhaa za mwanzo hazibadilishwi/,
      ),
    ).toBeTruthy();
    expect(sheet()).toBeTruthy();
  });

  it("offers neither to someone the server says may not, though it shows the stop", async () => {
    opened(product({ ...STOPPED, may_change: false }));

    const stop = await screen.findByRole("region", { name: "Haiuzwi tena" });
    expect(within(stop).getByText("Msambazaji ameacha")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Rudisha" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Acha kuuza" })).toBeNull();
  });
});
