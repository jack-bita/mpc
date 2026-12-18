// product-photo.test.tsx — Picha on a product's page (CAT-8), as Jack chose it (17 Dec 2026): its own card at the top,
// above Taarifa zake, with the photo or Hakuna picha; Piga picha and Chagua picha, and Ondoa picha while there is one,
// to whoever may change the product, while it is sold. The card and its sheets are the photos' own, shared with a
// worker's page, whose tests try every turn of them (worker-photo.test.tsx); here, what is a product's: its routes, its
// photo's smaller size, its address by the photo's id, its codes, its demo line, and the page's one line.
//
// The tests' browser (jsdom) opens no camera or gallery, and can read no photo: a test hands the file box a file, as
// the phone would, and the shrinking is a stand-in (shrink-photo.test.ts tests it). Fake data only: Pumba ya mahindi of
// the made-up MPC (src/test/products.ts).
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MESSAGES } from "@/i18n/language";
import { PRODUCT_PHOTO, shrinkFile } from "@/lib/shrink-photo";
import { answer, refusal, sent } from "@/test/fake-server";
import { product, productRoute, SELLER } from "@/test/products";
import { render } from "@/test/render";

import { ProductScreen } from "./product-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);
vi.mock("@/lib/shrink-photo", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/shrink-photo")>()),
  shrinkFile: vi.fn(),
}));

const ME = "/api/auth/me/";
const DEMO_OPEN = "/api/devices/v1/demo/open/";

/** Pumba ya mahindi, sold on Vyakula, which this person may change, with no photo yet. */
const PUMBA = product();
/** The photo it has in some tests. */
const SHOWN = "019a8400-0000-7000-8000-0000000000a1";
const PHOTO_ROUTE = `${productRoute(PUMBA.id)}photo/`;
const REMOVE_ROUTE = `${productRoute(PUMBA.id)}remove-photo/`;

/** What the phone's camera or gallery hands over, and the small JPEG it becomes. */
const FROM_THE_PHONE = new File(["a phone's own photo"], "IMG_0002.jpg", {
  type: "image/jpeg",
});
const SMALL_BYTES = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 4, 5, 6]);
const SMALL = new Blob([SMALL_BYTES], { type: "image/jpeg" });

beforeEach(() => {
  vi.mocked(shrinkFile).mockResolvedValue(SMALL);
  // jsdom has no addresses for a photo in memory: a pretend one, freed as the sheet closes.
  URL.createObjectURL = vi.fn(() => "blob:pumba");
  URL.revokeObjectURL = vi.fn();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.mocked(shrinkFile).mockReset();
  Reflect.deleteProperty(URL, "createObjectURL");
  Reflect.deleteProperty(URL, "revokeObjectURL");
});

/** The person is logged in, and the server holds `start`; `now` changes what it answers from then on. */
function theServerHas(start = PUMBA) {
  let held = start;
  answer("GET", ME, { status: 200, body: SELLER });
  answer("GET", productRoute(start.id), () => Response.json(held));
  return {
    now(changed: typeof PUMBA) {
      held = changed;
    },
  };
}

/** A server error code's own sentence in Swahili, as the page shows it. */
function sentence(code: string): string {
  let found: unknown = MESSAGES.sw.errors;
  for (const part of code.split("."))
    found = (found as Record<string, unknown>)[part];
  if (typeof found !== "string") throw new Error(`no sentence for ${code}`);
  return found;
}

/** Lets anything on its way to the server get there. */
const aMoment = () => new Promise((done) => setTimeout(done, 50));

const button = (name: string) =>
  screen.getByRole("button", { name }) as HTMLButtonElement;
const card = () => screen.getByRole("region", { name: "Picha" });
const sheetButton = (name: string) =>
  within(screen.getByRole("dialog")).getByRole("button", {
    name,
  }) as HTMLButtonElement;

/** The page open, with a photo picked from the gallery and shrunk, shown in the sheet. */
async function picked() {
  fireEvent.click(await screen.findByRole("button", { name: "Chagua picha" }));
  const box = document.querySelector<HTMLInputElement>(
    'input[type="file"]:not([capture])',
  );
  if (box === null) throw new Error("no file box behind Chagua picha");
  fireEvent.change(box, { target: { files: [FROM_THE_PHONE] } });
  await screen.findByRole("img", {
    name: "Picha mpya ya Pumba ya mahindi, bado haijahifadhiwa",
  });
}

describe("Picha on a product's page", () => {
  it("is its own card at the top, above Taarifa zake, saying Hakuna picha (Jack: A)", async () => {
    theServerHas();
    render(<ProductScreen id={PUMBA.id} />);

    const photo = await screen.findByRole("region", { name: "Picha" });
    const details = screen.getByRole("region", { name: "Taarifa zake" });
    expect(within(photo).getByText("Hakuna picha")).toBeTruthy();
    // Before it in the page's order: what a screen reader reads first, and what a phone shows first.
    expect(
      photo.compareDocumentPosition(details) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("shows the photo from the product's own address, by the photo's id, so the browser may keep it", async () => {
    theServerHas(product({ photo: SHOWN }));
    render(<ProductScreen id={PUMBA.id} />);

    const shown = (await screen.findByRole("img", {
      name: "Picha ya Pumba ya mahindi",
    })) as HTMLImageElement;
    expect(new URL(shown.src).pathname).toBe(PHOTO_ROUTE);
    expect(new URL(shown.src).searchParams.get("photo")).toBe(SHOWN);
  });

  it("offers its buttons to whoever may change it while it is sold; none to a seller, none once stopped", async () => {
    theServerHas(product({ photo: SHOWN }));
    const { unmount } = render(<ProductScreen id={PUMBA.id} />);
    await screen.findByRole("button", { name: "Piga picha" });
    expect(button("Chagua picha")).toBeTruthy();
    expect(button("Ondoa picha")).toBeTruthy();
    unmount();

    for (const shown of [
      product({ photo: SHOWN, may_change: false }),
      product({
        photo: SHOWN,
        status: "archived",
        stopped_at: "2026-12-10T07:00:00Z",
        stopped_reason: "Msambazaji ameacha kuileta",
      }),
    ]) {
      theServerHas(shown);
      const page = render(<ProductScreen id={shown.id} />);
      // The photo still shows: a seller sees it, as on its box.
      await screen.findByRole("img", { name: "Picha ya Pumba ya mahindi" });
      expect(within(card()).queryAllByRole("button")).toEqual([]);
      page.unmount();
    }
  });

  it("shrinks the photo to a product's size, and Hifadhi sends it to the product's own route (Done when #1, #4)", async () => {
    const server = theServerHas();
    answer("PUT", PHOTO_ROUTE, (request) => {
      const changed = {
        ...PUMBA,
        photo: new URL(request.url).searchParams.get("photo"),
      };
      server.now(changed);
      return Response.json(changed);
    });
    render(<ProductScreen id={PUMBA.id} />);
    await picked();

    // 800 px and about 60 KB, never a face's 1,600 px and 150 KB.
    expect(shrinkFile).toHaveBeenCalledWith(FROM_THE_PHONE, PRODUCT_PHOTO);
    fireEvent.click(sheetButton("Hifadhi"));

    // On the page's one line, which every Sheet on it uses, with the keyboard on it (news-line.tsx).
    const line = await screen.findByText(
      "Picha ya Pumba ya mahindi imehifadhiwa.",
    );
    await waitFor(() =>
      expect(document.activeElement?.contains(line)).toBe(true),
    );
    expect(
      screen.getAllByText("Picha ya Pumba ya mahindi imehifadhiwa."),
    ).toHaveLength(1);
    // The page's line, above the cards, never one of the card's own.
    expect(card().contains(line)).toBe(false);
    const puts = sent.filter((request) => request.method === "PUT");
    expect(puts).toHaveLength(1);
    const [put] = puts as [Request];
    const asked = new URL(put.url).searchParams;
    // A first photo replaces none: said by leaving it out.
    expect(asked.get("instead_of")).toBeNull();
    expect(put.headers.get("Content-Type")).toBe("image/jpeg");
    expect(new Uint8Array(await put.clone().arrayBuffer())).toEqual(
      SMALL_BYTES,
    );
    const shown = (await within(card()).findByRole("img", {
      name: "Picha ya Pumba ya mahindi",
    })) as HTMLImageElement;
    expect(new URL(shown.src).searchParams.get("photo")).toBe(
      asked.get("photo"),
    );
  });

  it("names the photo it replaces, the one on the screen as it was picked (Done when #2)", async () => {
    theServerHas(product({ photo: SHOWN }));
    answer("PUT", PHOTO_ROUTE, (request) =>
      Response.json({
        ...PUMBA,
        photo: new URL(request.url).searchParams.get("photo"),
      }),
    );
    render(<ProductScreen id={PUMBA.id} />);
    await picked();
    fireEvent.click(sheetButton("Hifadhi"));
    await aMoment();

    const put = sent.find((request) => request.method === "PUT");
    expect(new URL(put?.url ?? "").searchParams.get("instead_of")).toBe(SHOWN);
  });

  it("on the demo, shows the photo and saves nothing, with the product's own line (Done when #6)", async () => {
    theServerHas();
    answer("GET", DEMO_OPEN, { status: 200, body: { open: true } });
    render(<ProductScreen id={PUMBA.id} />);
    await picked();

    const sheet = screen.getByRole("dialog");
    await within(sheet).findByText(sentence("demo.product_photos_fixed"));
    expect(sheetButton("Hifadhi").disabled).toBe(true);
    await aMoment();
    expect(sent.filter((request) => request.method === "PUT")).toEqual([]);
  });

  it("closes and says so when the product was stopped meanwhile, and reads it again", async () => {
    const server = theServerHas();
    answer("PUT", PHOTO_ROUTE, () => {
      server.now(product({ status: "archived" }));
      return Response.json(refusal(400, "product.archived").body, {
        status: 400,
      });
    });
    render(<ProductScreen id={PUMBA.id} />);
    await picked();
    fireEvent.click(sheetButton("Hifadhi"));

    await screen.findByText(sentence("product.archived"));
    expect(screen.queryByRole("dialog")).toBeNull();
    // Read again: the stopped product shows no buttons any more.
    await waitFor(() =>
      expect(within(card()).queryAllByRole("button")).toEqual([]),
    );
  });

  it("closes and says so when someone else changed the photo first", async () => {
    theServerHas();
    answer("PUT", PHOTO_ROUTE, refusal(409, "version_conflict"));
    render(<ProductScreen id={PUMBA.id} />);
    await picked();
    fireEvent.click(sheetButton("Hifadhi"));

    await screen.findByText(
      "Picha ya Pumba ya mahindi imebadilishwa na mtu mwingine tangu ulipoifungua. Angalia ilivyo sasa.",
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("Ondoa picha on a product's page", () => {
  it("takes the photo off with a reason, and the card says Hakuna picha (Done when #3)", async () => {
    const server = theServerHas(product({ photo: SHOWN }));
    answer("POST", REMOVE_ROUTE, () => {
      server.now(PUMBA);
      return Response.json(PUMBA);
    });
    render(<ProductScreen id={PUMBA.id} />);
    fireEvent.click(await screen.findByRole("button", { name: "Ondoa picha" }));
    const sheet = screen.getByRole("dialog", {
      name: "Ondoa picha ya Pumba ya mahindi",
    });
    fireEvent.change(within(sheet).getByLabelText("Sababu"), {
      target: { value: "Ni mfuko mwingine" },
    });
    fireEvent.click(sheetButton("Ondoa picha"));

    await screen.findByText("Picha ya Pumba ya mahindi imeondolewa.");
    expect(within(card()).getByText("Hakuna picha")).toBeTruthy();
    const removal = sent.find((request) =>
      request.url.endsWith("/remove-photo/"),
    );
    expect(await removal?.json()).toEqual({
      photo: SHOWN,
      reason: "Ni mfuko mwingine",
    });
  });

  it("asks for a reason in the product's own words, and sends nothing", async () => {
    theServerHas(product({ photo: SHOWN }));
    render(<ProductScreen id={PUMBA.id} />);
    fireEvent.click(await screen.findByRole("button", { name: "Ondoa picha" }));
    fireEvent.click(sheetButton("Ondoa picha"));

    expect(
      await within(screen.getByRole("dialog")).findByText(
        sentence("product.reason_required"),
      ),
    ).toBeTruthy();
    await aMoment();
    expect(sent.filter((request) => request.method === "POST")).toEqual([]);
  });
});
