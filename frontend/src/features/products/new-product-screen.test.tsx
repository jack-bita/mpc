// new-product-screen.test.tsx — Bidhaa mpya (CAT-4), as Jack drew it: Pumba ya mahindi typed in, on Vyakula, counted in
// kg, tagged Ng'ombe, with "Mfuko 50 kg" at 65,000 (jumla 62,000, floor 60,000) and "Kilo" at 1,400 (E1, E2); one
// Hifadhi sends it all, and the page lands on the product's own page with "Pumba ya mahindi imeongezwa.". And: each
// mistake beside its own box, a kipimo's inside that kipimo; a send tried again keeps its ids; the sides a person may
// add on; the shop's tags by group, or a line when it has none; Ondoa kipimo hiki.
import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { product, PRODUCTS_ROUTE, SELLER, shopTags } from "@/test/products";
import { render } from "@/test/render";
import { router } from "@/test/router";

import { forgetNews, peekNews } from "./page-news";
import { NewProductScreen } from "./new-product-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const TAGS = "/api/v1/catalog/tags/";
const BOTH_KEYS = ["product.manage", "price.change"];

/** Meneja: both keys on both sides. */
const MANAGER = whoIsHere([
  { side: DAWA, permissions: BOTH_KEYS },
  { side: VYAKULA, permissions: BOTH_KEYS },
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
const CHAKULA = {
  id: "019a9000-0000-7000-8000-00000000bbbd",
  group: "use",
  name: "Chakula",
};

/** The page opened by `me`, with the shop's tags. */
function opened(me = MANAGER, tags = [NGOMBE, KUKU, CHAKULA]) {
  answer("GET", ME, { status: 200, body: me });
  answer("GET", TAGS, { status: 200, body: shopTags(tags) });
  render(<NewProductScreen />);
}

const type = (label: string, value: string, inside?: HTMLElement) =>
  fireEvent.change((inside ? within(inside) : screen).getByLabelText(label), {
    target: { value },
  });
const tick = (name: string, inside?: HTMLElement) =>
  fireEvent.click((inside ? within(inside) : screen).getByText(name));
const kipimo = (number: number) =>
  screen.getByRole("group", { name: `Kipimo ${number}` });
const save = () =>
  fireEvent.click(screen.getByRole("button", { name: "Hifadhi" }));

/** What the page sent to add a product: their bodies, in order. */
async function adds(): Promise<Record<string, unknown>[]> {
  const posts = sent.filter(
    (request) =>
      request.method === "POST" &&
      new URL(request.url).pathname === PRODUCTS_ROUTE,
  );
  return Promise.all(posts.map((request) => request.clone().json()));
}

/** Pumba as Jack drew it, typed into the form. */
async function typePumba() {
  await screen.findByLabelText("Jina");
  type("Jina", "Pumba ya mahindi");
  type("Majina mengine wanayosema wateja", "pumba, bran, ");
  tick("Vyakula");
  tick("kg");
  tick("Ng'ombe");
  const bag = kipimo(1);
  type("Jina la kipimo", "Mfuko 50 kg", bag);
  type("Neno kwa kimoja", "mfuko", bag);
  type("Neno kwa vingi", "mifuko", bag);
  type("Kimoja ni kg", "50", bag);
  type("Bei ya rejareja (TSh)", "65,000", bag);
  type("Bei ya jumla (TSh)", "62000", bag);
  type("Bei ya chini kabisa (TSh)", "60 000", bag);
  fireEvent.click(screen.getByRole("button", { name: "+ Kipimo kingine" }));
  const kilo = kipimo(2);
  type("Jina la kipimo", "Kilo", kilo);
  type("Neno kwa kimoja", "kilo", kilo);
  type("Neno kwa vingi", "kilo", kilo);
  type("Kimoja ni kg", "1", kilo);
  tick("Kinapimwa kwenye mzani", kilo);
  type("Bei ya rejareja (TSh)", "1400", kilo);
}

const UUID = expect.stringMatching(/^[0-9a-f-]{36}$/);

// 15 seconds, not Vitest's 5: Pumba is about twenty boxes typed one by one, which took 7.6 s once every test file ran at
// once, as CI runs them (the PIN tiles' long tests have the same, at-the-device.test.tsx).
describe("Bidhaa mpya", { timeout: 15_000 }, () => {
  it("adds Pumba in one Hifadhi, and lands on its page with the line that says so (E1, E2)", async () => {
    opened();
    answer("POST", PRODUCTS_ROUTE, { status: 201, body: product() });
    await typePumba();

    save();

    await vi.waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith(
        `/products/view/?id=${product().id}`,
      ),
    );
    // Money and sizes as text, never a number (rule 3); the commas and spaces Baba types gone; jumla and the floor
    // none where left empty; the ids made here.
    expect(await adds()).toEqual([
      {
        id: UUID,
        name: "Pumba ya mahindi",
        other_names: ["pumba", "bran"],
        base_unit: "kg",
        sides: [VYAKULA.id],
        tags: [NGOMBE.id],
        tracks_batches: false,
        prescription_only: false,
        units: [
          {
            id: UUID,
            price_id: UUID,
            name: "Mfuko 50 kg",
            word_one: "mfuko",
            word_many: "mifuko",
            factor: "50",
            is_weighed: false,
            retail: "65000",
            jumla: "62000",
            floor: "60000",
          },
          {
            id: UUID,
            price_id: UUID,
            name: "Kilo",
            word_one: "kilo",
            word_many: "kilo",
            factor: "1",
            is_weighed: true,
            retail: "1400",
            jumla: null,
            floor: null,
          },
        ],
      },
    ]);
    expect(peekNews()).toEqual({
      product: product().id,
      sentence: "Pumba ya mahindi imeongezwa.",
    });
    forgetNews();
  });

  it("is titled Bidhaa mpya, and its arrow leads to Bidhaa in its own place from a bookmark", async () => {
    opened();
    vi.spyOn(window.history, "length", "get").mockReturnValue(1);

    await screen.findByLabelText("Jina");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Bidhaa mpya",
    );
    fireEvent.click(screen.getByRole("button", { name: "Rudi ulipotoka" }));
    expect(router.replace).toHaveBeenCalledWith("/products/");
  });

  it("says each empty box beside it, a kipimo's inside that kipimo, and sends nothing", async () => {
    opened();
    await screen.findByLabelText("Jina");

    save();

    expect(
      screen.getByText("Andika jina la bidhaa, kwa mfano Pumba."),
    ).toBeTruthy();
    expect(
      screen.getByText("Chagua angalau upande mmoja wa kuuza bidhaa hii."),
    ).toBeTruthy();
    const bag = kipimo(1);
    expect(
      within(bag).getByText("Andika jina la kipimo, kwa mfano Mfuko 50 kg."),
    ).toBeTruthy();
    // Both words, each beside its own box.
    expect(
      within(bag).getAllByText(
        "Andika neno la kuhesabu, kwa mfano mfuko na mifuko.",
      ),
    ).toHaveLength(2);
    expect(
      within(bag)
        .getByLabelText("Kimoja ni kiasi gani?")
        .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(
      within(bag)
        .getByLabelText("Bei ya rejareja (TSh)")
        .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(
      screen
        .getByRole("radiogroup", { name: "Inahesabiwa kwa" })
        .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(await adds()).toEqual([]);
  });

  it("refuses a size or a price that isn't one, beside its box", async () => {
    opened();
    await typePumba();
    const bag = kipimo(1);
    // A comma is never read as a point; cents are no shop money.
    type("Kimoja ni kg", "0,5", bag);
    type("Bei ya jumla (TSh)", "62000.50", bag);
    type("Bei ya chini kabisa (TSh)", "elfu sitini", bag);

    save();

    expect(
      within(bag).getByText("Ukubwa wa kipimo lazima uwe zaidi ya sifuri."),
    ).toBeTruthy();
    expect(
      within(bag).getByText(
        "Bei ya jumla lazima iwe shilingi kamili, zaidi ya sifuri.",
      ),
    ).toBeTruthy();
    expect(
      within(bag).getByText(
        "Bei ya chini kabisa lazima iwe shilingi kamili, zaidi ya sifuri.",
      ),
    ).toBeTruthy();
    expect(await adds()).toEqual([]);
  });

  it("says the server's refusal of a kipimo inside that kipimo, and a taken name beside Jina", async () => {
    opened();
    answer(
      "POST",
      PRODUCTS_ROUTE,
      refusal(
        400,
        "invalid",
        {},
        {
          name: ["product.name_taken"],
          "units.1.retail": ["price.floor_above_retail"],
        },
      ),
    );
    await typePumba();

    save();

    expect(
      await within(kipimo(2)).findByText(
        "Bei ya chini kabisa haiwezi kuzidi bei ya rejareja.",
      ),
    ).toBeTruthy();
    expect(within(kipimo(1)).queryByText(/haiwezi kuzidi/)).toBeNull();
    expect(screen.getByLabelText("Jina").getAttribute("aria-invalid")).toBe(
      "true",
    );
    expect(
      screen.getByText("Bidhaa nyingine tayari ina jina hili."),
    ).toBeTruthy();
    // Said beside the boxes alone, never again above Hifadhi.
    expect(screen.queryByRole("alert")).toBeNull();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("says a refusal of a box it has no line for above Hifadhi, never nowhere", async () => {
    // Kinapimwa kwenye mzani is a tick with no line of its own for a mistake: the server's word on it shows above
    // Hifadhi, as a form says what no box names (CAT-4's review).
    opened();
    answer(
      "POST",
      PRODUCTS_ROUTE,
      refusal(400, "invalid", {}, { "units.0.is_weighed": ["incorrect_type"] }),
    );
    await typePumba();

    save();

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("sends the same ids when the same boxes are tried again, and new ones once a box changed", async () => {
    opened();
    // The first answer lost: the server's own problem, then tried again.
    answer("POST", PRODUCTS_ROUTE, refusal(500, "server_error"));
    await typePumba();

    save();
    await screen.findByRole("alert");
    save();
    await vi.waitFor(async () => expect(await adds()).toHaveLength(2));
    type("Jina", "Pumba ya ngano");
    save();
    await vi.waitFor(async () => expect(await adds()).toHaveLength(3));

    const [first, again, changed] = await adds();
    expect(again).toEqual(first);
    expect(changed?.id).not.toEqual(first?.id);
  });

  it("offers an Order writer on Vyakula alone only Vyakula, ticked already", async () => {
    opened(whoIsHere([{ side: VYAKULA, permissions: BOTH_KEYS }]));

    const sides = await screen.findByRole("group", {
      name: "Inauzwa upande gani?",
    });
    expect(
      within(sides)
        .getAllByRole("checkbox")
        .map((box) => [
          box.closest("label")?.textContent,
          box.getAttribute("aria-checked"),
        ]),
    ).toEqual([["Vyakula", "true"]]);
  });

  it("offers only the sides where the person may price too", async () => {
    // product.manage on both sides, price.change on Dawa alone: the form types prices, so Vyakula isn't offered.
    opened(
      whoIsHere([
        { side: DAWA, permissions: BOTH_KEYS },
        { side: VYAKULA, permissions: ["product.manage"] },
      ]),
    );

    const sides = await screen.findByRole("group", {
      name: "Inauzwa upande gani?",
    });
    expect(
      within(sides)
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual(["Dawa"]);
  });

  it("shows someone who may not add a product the server's sentence, and no form", async () => {
    opened(SELLER);

    expect(
      await screen.findByText("Huna ruhusa ya kufanya hili."),
    ).toBeTruthy();
    expect(screen.queryByLabelText("Jina")).toBeNull();
    // Nothing asked for a form it won't show.
    expect(sent.some((request) => request.url.endsWith(TAGS))).toBe(false);
  });

  it("offers the shop's tags by group, and says when it has none", async () => {
    opened();

    expect(
      within(await screen.findByRole("group", { name: "Mnyama" }))
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual(["Ng'ombe", "Kuku"]);
    expect(
      within(screen.getByRole("group", { name: "Matumizi" }))
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual(["Chakula"]);
  });

  it("names the tag groups Lebo, for a screen reader, with its hint and the server's word on them", async () => {
    // A screen reader that enters Mnyama's boxes hears Lebo first, and a refused tag (tags.0) said on the group
    // (CAT-4's review).
    opened();
    answer(
      "POST",
      PRODUCTS_ROUTE,
      refusal(400, "invalid", {}, { "tags.0": ["does_not_exist"] }),
    );
    await typePumba();

    save();

    const lebo = await screen.findByRole("group", { name: "Lebo" });
    expect(within(lebo).getByRole("group", { name: "Mnyama" })).toBeTruthy();
    await screen.findByText("Ulichochagua hakipo.");
    const said = lebo
      .getAttribute("aria-describedby")
      ?.split(" ")
      .map((id) => document.getElementById(id)?.textContent);
    expect(said).toEqual([
      "Wateja wakitafuta neno la lebo, wataipata bidhaa hii.",
      "Ulichochagua hakipo.",
    ]);
  });

  it("says the shop has no tags yet, as a link to Lebo za duka (CAT-10)", async () => {
    opened(MANAGER, []);

    const link = await screen.findByRole("link", {
      name: "Duka bado halina lebo.",
    });
    expect(link.getAttribute("href")).toMatch(/^\/products\/tags\/?$/);
  });

  it("holds Ondoa and + Kipimo kingine while Hifadhi's send is on its way", async () => {
    opened();
    // An answer that waits until the test lets it go: a slow line at the shop.
    let letGo: (answer: Response) => void = () => undefined;
    answer(
      "POST",
      PRODUCTS_ROUTE,
      () => new Promise<Response>((resolve) => (letGo = resolve)),
    );
    await typePumba();

    save();

    // Taken away mid-send, a kipimo would vanish from the form while the server saves it, and Hifadhi would come back
    // on for a second send of another form (CAT-4's review).
    const remove = within(kipimo(2)).getByRole("button", {
      name: "Ondoa kipimo hiki",
    });
    await vi.waitFor(() =>
      expect((remove as HTMLButtonElement).disabled).toBe(true),
    );
    expect(
      (
        screen.getByRole("button", {
          name: "+ Kipimo kingine",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
    // The request reaches the server a moment after the buttons are held: only then is there an answer to let go.
    await vi.waitFor(async () => expect(await adds()).toHaveLength(1));
    letGo(Response.json(product(), { status: 201 }));
    await vi.waitFor(() => expect(router.replace).toHaveBeenCalled());
    forgetNews();
  });

  it("forgets the server's mistakes with an Ondoa, as they name each kipimo by its place", async () => {
    // Three vipimo, the third's price refused (units.2.retail). Ondoa on the second moves the third into place 1: kept,
    // the mistake would now be said inside a kipimo with nothing wrong, or in none (CAT-4's review).
    opened();
    answer(
      "POST",
      PRODUCTS_ROUTE,
      refusal(
        400,
        "invalid",
        {},
        {
          "units.2.retail": ["price.floor_above_retail"],
        },
      ),
    );
    await typePumba();
    fireEvent.click(screen.getByRole("button", { name: "+ Kipimo kingine" }));
    const third = kipimo(3);
    type("Jina la kipimo", "Robo", third);
    type("Neno kwa kimoja", "robo", third);
    type("Neno kwa vingi", "robo", third);
    type("Kimoja ni kg", "0.25", third);
    type("Bei ya rejareja (TSh)", "400", third);
    save();
    const mistake = "Bei ya chini kabisa haiwezi kuzidi bei ya rejareja.";
    expect(await within(kipimo(3)).findByText(mistake)).toBeTruthy();

    fireEvent.click(
      within(kipimo(2)).getByRole("button", { name: "Ondoa kipimo hiki" }),
    );

    // Robo is Kipimo 2 now, and nothing is said anywhere.
    expect(
      (within(kipimo(2)).getByLabelText("Jina la kipimo") as HTMLInputElement)
        .value,
    ).toBe("Robo");
    expect(screen.queryByText(mistake)).toBeNull();
  });

  it("keeps the first kipimo, and takes another away with Ondoa kipimo hiki", async () => {
    opened();
    await screen.findByLabelText("Jina");
    // The first is the counter's first pick: it always stays.
    expect(
      within(kipimo(1)).queryByRole("button", { name: "Ondoa kipimo hiki" }),
    ).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "+ Kipimo kingine" }));
    // A kipimo just added: the keyboard in its first box.
    expect(document.activeElement).toBe(
      within(kipimo(2)).getByLabelText("Jina la kipimo"),
    );

    fireEvent.click(
      within(kipimo(2)).getByRole("button", { name: "Ondoa kipimo hiki" }),
    );

    expect(screen.queryByRole("group", { name: "Kipimo 2" })).toBeNull();
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "+ Kipimo kingine" }),
    );
  });

  it("names the size by the base unit picked", async () => {
    opened();
    await screen.findByLabelText("Jina");
    expect(
      within(kipimo(1)).getByLabelText("Kimoja ni kiasi gani?"),
    ).toBeTruthy();

    tick("lita");

    expect(within(kipimo(1)).getByLabelText("Kimoja ni lita")).toBeTruthy();
  });
});
