// edit-product-screen.test.tsx — Badilisha (CAT-9), as the card draws it: Pumba ya mahindi's boxes filled in from its
// page, its base unit said in words as a kipimo counts in kg; renamed "Pumba ya mahindi nyeupe", tagged Kuku too, and
// sent with the version the form opened on, landing back on its page with the line that says so. And: nothing changed
// sends nothing; an empty name is said beside Jina; the server's words beside their boxes, or above Hifadhi (batches
// kept once stock moves, STK-1); someone else's change first (409) ends the form with a line on the page; who may,
// and a stopped product, say why instead.
import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { product, productRoute, shopTags } from "@/test/products";
import { render } from "@/test/render";
import { router } from "@/test/router";

import { EditProductScreen } from "./edit-product-screen";
import { forgetNews, peekNews } from "./page-news";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const TAGS = "/api/v1/catalog/tags/";

/** Meneja: product.manage on both sides. */
const MANAGER = whoIsHere([
  { side: DAWA, permissions: ["product.manage"] },
  { side: VYAKULA, permissions: ["product.manage"] },
]);

const NGOMBE = {
  id: "019a9000-0000-7000-8000-00000000bbbb",
  group: "animal",
  name: "Ng'ombe",
};
const KUKU = {
  id: "019a9000-0000-7000-8000-00000000bbbc",
  group: "animal",
  name: "Kuku",
};

const PUMBA = product({ version: 3 });

/** The page opened on `body`, with the shop's tags. */
function opened(body = PUMBA) {
  forgetNews();
  answer("GET", ME, { status: 200, body: MANAGER });
  answer("GET", productRoute(body.id), { status: 200, body });
  answer("GET", TAGS, { status: 200, body: shopTags([NGOMBE, KUKU]) });
  render(<EditProductScreen id={body.id} />);
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const save = () =>
  fireEvent.click(screen.getByRole("button", { name: "Hifadhi" }));

/** What the page sent to change the product: their bodies, in order. */
async function changes(): Promise<Record<string, unknown>[]> {
  const patches = sent.filter(
    (request) =>
      request.method === "PATCH" &&
      new URL(request.url).pathname === productRoute(PUMBA.id),
  );
  return Promise.all(patches.map((request) => request.clone().json()));
}

/** Back on the product's page, in this page's place (no move inside the app came first here). */
async function wentBack() {
  await vi.waitFor(() =>
    expect(router.replace).toHaveBeenCalledWith(
      `/products/view/?id=${PUMBA.id}`,
    ),
  );
}

describe("Badilisha", () => {
  it("opens on Pumba as its page shows it, the base unit in words", async () => {
    opened();

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Badilisha Pumba ya mahindi",
      }),
    ).toBeTruthy();
    expect(
      ((await screen.findByLabelText("Jina")) as HTMLInputElement).value,
    ).toBe("Pumba ya mahindi");
    expect(
      (
        screen.getByLabelText(
          "Majina mengine wanayosema wateja",
        ) as HTMLInputElement
      ).value,
    ).toBe("pumba, bran");
    expect(
      screen.getByText("Haibadiliki: vipimo vyake vinahesabiwa kwa kg."),
    ).toBeTruthy();
    // No choice of unit: the server would refuse one (product.base_unit_fixed).
    expect(screen.queryByRole("radio", { name: "lita" })).toBeNull();
    expect(
      (
        screen.getByRole("checkbox", { name: "Ng'ombe" }) as HTMLElement
      ).getAttribute("aria-checked"),
    ).toBe("true");
  });

  it("renames Pumba, ticks Kuku, sends the version it opened on, and lands back with its line", async () => {
    opened();
    answer("PATCH", productRoute(PUMBA.id), {
      status: 200,
      body: product({ version: 4, name: "Pumba ya mahindi nyeupe" }),
    });
    await screen.findByLabelText("Jina");

    type("Jina", "  Pumba ya mahindi nyeupe ");
    type("Majina mengine wanayosema wateja", "pumba, bran, pumba nyeupe,");
    fireEvent.click(screen.getByText("Kuku"));
    fireEvent.click(screen.getByText("Inauzwa kwa cheti cha daktari tu"));
    save();

    await wentBack();
    expect(await changes()).toEqual([
      {
        version: 3,
        name: "Pumba ya mahindi nyeupe",
        other_names: ["pumba", "bran", "pumba nyeupe"],
        base_unit: "kg",
        tags: [NGOMBE.id, KUKU.id].sort(),
        tracks_batches: false,
        prescription_only: true,
      },
    ]);
    expect(peekNews()).toEqual({
      product: PUMBA.id,
      sentence: "Pumba ya mahindi nyeupe imebadilishwa.",
    });
  });

  it("sends nothing when nothing changed, and says so on the page", async () => {
    opened();
    await screen.findByLabelText("Jina");

    // Spaces around the name and a trailing comma change nothing the server keeps.
    type("Jina", "Pumba ya mahindi ");
    type("Majina mengine wanayosema wateja", "pumba,  bran,");
    save();

    await wentBack();
    expect(await changes()).toEqual([]);
    expect(peekNews()?.sentence).toBe("Hukubadilisha chochote.");
  });

  it("says an empty name beside Jina, and sends nothing", async () => {
    opened();
    await screen.findByLabelText("Jina");

    type("Jina", "   ");
    save();

    expect(
      await screen.findByText("Andika jina la bidhaa, kwa mfano Pumba."),
    ).toBeTruthy();
    expect(await changes()).toEqual([]);
  });

  it("says the server's taken name beside Jina", async () => {
    opened();
    answer(
      "PATCH",
      productRoute(PUMBA.id),
      refusal(400, "invalid", {}, { name: ["product.name_taken"] }),
    );
    await screen.findByLabelText("Jina");

    type("Jina", "Chumvi ya madini");
    save();

    const box = screen.getByLabelText("Jina");
    await vi.waitFor(() =>
      expect(box.getAttribute("aria-invalid")).toBe("true"),
    );
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("ends the form with a line on the page when someone else changed Pumba first", async () => {
    opened();
    answer("PATCH", productRoute(PUMBA.id), refusal(409, "version_conflict"));
    await screen.findByLabelText("Jina");

    type("Jina", "Pumba nyeupe");
    save();

    await wentBack();
    expect(peekNews()?.sentence).toBe(
      "Pumba ya mahindi imebadilishwa na mtu mwingine tangu ulipofungua fomu, au Hifadhi yako ya kwanza ilifika. Iangalie ilivyo sasa, kisha ubadilishe tena ukihitaji.",
    );
  });

  it("says the demo's refusal of a seed product above Hifadhi", async () => {
    opened();
    answer(
      "PATCH",
      productRoute(PUMBA.id),
      refusal(400, "demo.products_fixed"),
    );
    await screen.findByLabelText("Jina");

    type("Jina", "xxx");
    save();

    expect(
      await screen.findByText(/Kwenye demo, bidhaa za mwanzo hazibadilishwi/),
    ).toBeTruthy();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("says above Hifadhi that batches are kept once the stock has moved", async () => {
    opened();
    // The tick has no box of its own to speak beside: the server's sentence goes above Hifadhi (STK-1).
    answer(
      "PATCH",
      productRoute(PUMBA.id),
      refusal(
        400,
        "invalid",
        {},
        { tracks_batches: ["product.batches_fixed"] },
      ),
    );
    await screen.findByLabelText("Jina");

    fireEvent.click(
      screen.getByRole("checkbox", { name: "Ina bechi na tarehe ya kuisha" }),
    );
    save();

    expect(
      await screen.findByText(
        "Bechi haziwezi kuwashwa wala kuzimwa: mzigo wa bidhaa hii tayari umeingia au kutoka.",
      ),
    ).toBeTruthy();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("offers the four units while no kipimo counts in one", async () => {
    opened(product({ base_unit_fixed: false, units: [] }));

    expect(await screen.findByRole("radio", { name: "lita" })).toBeTruthy();
    expect(
      screen.queryByText("Haibadiliki: vipimo vyake vinahesabiwa kwa kg."),
    ).toBeNull();
  });

  it("says why, with no form, to someone who may not change it", async () => {
    opened(product({ may_change: false }));

    expect(
      await screen.findByText("Huna ruhusa ya kufanya hili."),
    ).toBeTruthy();
    expect(screen.queryByLabelText("Jina")).toBeNull();
  });

  it("says why, with no form, for a stopped product", async () => {
    opened(product({ status: "archived" }));

    expect(
      await screen.findByText("Bidhaa hii haiuzwi tena. Irudishe kwanza."),
    ).toBeTruthy();
    expect(screen.queryByLabelText("Jina")).toBeNull();
  });
});
