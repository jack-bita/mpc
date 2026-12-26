// products-screen.test.tsx — Bidhaa shows the shop's products as boxes, and asks the server as someone searches
// (CAT-3).
//
//     a box        Pumba ya mahindi / pumba, bran / Vyakula / Mfuko 50 kg / TSh 65,000
//     no price     Sabuni ya mbwa / … / Kipande / Bado haina bei
//     the search   typed "kupe" → one question, once the typing pauses, kept in the address (?q=kupe)
//     close        "pmba" → "Hakuna inayolingana na “pmba”. Zinazokaribia:", then Pumba
//     a photo      small, left of the name, from the product's own address, loaded as the box comes into view (CAT-8)
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import {
  PRODUCTS_ROUTE,
  productLine,
  productsPage,
  SELLER,
} from "@/test/products";
import { render } from "@/test/render";

import { forgetNews, leaveNews } from "./page-news";
import { ProductsScreen } from "./products-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";

beforeEach(() => {
  window.history.replaceState(null, "", "/products/");
});

/** The seller is logged in, and the list answers `pages`, each search by what it asked, `""` for none. */
function theShopSells(
  pages: Record<string, ReturnType<typeof productsPage>>,
): void {
  answer("GET", ME, { status: 200, body: SELLER });
  answer("GET", PRODUCTS_ROUTE, (request) => {
    const url = new URL(request.url);
    const asked = url.searchParams.get("q") ?? "";
    const page = url.searchParams.get("cursor");
    return Response.json(pages[page ?? asked] ?? productsPage([]));
  });
}

/** The searches the page asked the server, in order: "" for the whole list. */
function searchesAsked(): string[] {
  return sent
    .map((request) => new URL(request.url))
    .filter((url) => url.pathname === PRODUCTS_ROUTE)
    .map((url) => url.searchParams.get("q") ?? "");
}

async function boxes(): Promise<HTMLElement[]> {
  return within(await screen.findByRole("list")).getAllByRole("listitem");
}

function searchBox(): HTMLInputElement {
  return screen.getByRole<HTMLInputElement>("searchbox", {
    name: "Tafuta bidhaa",
  });
}

describe("Bidhaa", () => {
  it("shows each product as a box: its names, sides, unit and today's price", async () => {
    theShopSells({
      "": productsPage([
        productLine(),
        productLine({
          name: "Chumvi ya madini",
          other_names: ["jiwe la chumvi", "mineral lick"],
          sides: ["Dawa", "Vyakula"],
          unit: "Kipande 2 kg",
          retail: "5000.00",
        }),
      ]),
    });

    render(<ProductsScreen />);

    const [pumba, lick] = await boxes();
    expect(within(pumba!).getByRole("heading").textContent).toBe(
      "Pumba ya mahindi",
    );
    expect(pumba!.textContent).toContain("pumba, bran");
    expect(pumba!.textContent).toContain("Vyakula");
    expect(pumba!.textContent).toContain("Mfuko 50 kg");
    expect(pumba!.textContent).toMatch(/TSh\s65,000/);
    expect(lick!.textContent).toContain("Dawa, Vyakula");
    expect(lick!.textContent).toContain("jiwe la chumvi, mineral lick");
  });

  it("opens a product's own page from its name", async () => {
    // A link, not a button: the move stays in the app, and the page's arrow comes back to this search (CAT-4).
    const pumba = productLine();
    theShopSells({ "": productsPage([pumba]) });

    render(<ProductsScreen />);

    const [box] = await boxes();
    const name = within(box!).getByRole("link", { name: "Pumba ya mahindi" });
    // The slash before "?" as the built app writes it (trailingSlash); Next.js's link in a test leaves it out.
    expect(name.getAttribute("href")).toMatch(
      new RegExp(`^/products/view/?\\?id=${pumba.id}$`),
    );
  });

  it("shows a product's photo small, left of its name, loaded only as its box comes into view (CAT-8; Jack: A)", async () => {
    const photo = "019a8400-0000-7000-8000-0000000000b1";
    const pumba = productLine({ photo });
    theShopSells({ "": productsPage([pumba]) });

    render(<ProductsScreen />);

    const [box] = await boxes();
    const shown = box!.querySelector("img");
    if (shown === null) throw new Error("no photo on Pumba's box");
    // From the product's own route, by the photo's id, which the browser may keep (productPhotoAddress).
    const address = new URL(shown.src);
    expect(address.pathname).toBe(`${PRODUCTS_ROUTE}${pumba.id}/photo/`);
    expect(address.searchParams.get("photo")).toBe(photo);
    // 50 boxes a page on a phone's bundle: each asks for its photo only as it comes into view.
    expect(shown.getAttribute("loading")).toBe("lazy");
    // The name stands beside it: a screen reader says it once, never "Picha ya Pumba ya mahindi, Pumba ya mahindi".
    expect(shown.getAttribute("alt")).toBe("");
    // Left of the name: before it in the box.
    const name = within(box!).getByRole("heading");
    expect(
      shown.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("shows no photo on a box of a product with none (Jack, CAT-3: A)", async () => {
    theShopSells({ "": productsPage([productLine()]) });

    render(<ProductsScreen />);

    const [box] = await boxes();
    expect(box!.querySelector("img")).toBeNull();
  });

  it("takes away a photo that doesn't open, never a broken picture", async () => {
    theShopSells({
      "": productsPage([
        productLine({ photo: "019a8400-0000-7000-8000-0000000000b2" }),
      ]),
    });

    render(<ProductsScreen />);

    const [box] = await boxes();
    fireEvent.error(box!.querySelector("img")!);
    await waitFor(() => expect(box!.querySelector("img")).toBeNull());
    // The name stays, as with no photo.
    expect(within(box!).getByRole("heading").textContent).toBe(
      "Pumba ya mahindi",
    );
  });

  it("shows Ongeza to someone who may add and price a product on a side, opening Bidhaa mpya (CAT-4)", async () => {
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([
        { side: DAWA, permissions: ["sale.write"] },
        { side: VYAKULA, permissions: ["product.manage", "price.change"] },
      ]),
    });
    answer("GET", PRODUCTS_ROUTE, { status: 200, body: productsPage([]) });

    render(<ProductsScreen />);

    const add = await screen.findByRole("link", { name: "Ongeza" });
    expect(add.getAttribute("href")).toMatch(/^\/products\/new\/?$/);
  });

  it.each([
    ["a seller", ["sale.write"]],
    // The form types prices: product.manage alone is not enough (CAT-4's default).
    ["someone who may add but not price", ["product.manage"]],
  ])("shows no Ongeza to %s", async (_who, keys) => {
    answer("GET", ME, {
      status: 200,
      body: whoIsHere([{ side: DAWA, permissions: keys }]),
    });
    answer("GET", PRODUCTS_ROUTE, { status: 200, body: productsPage([]) });

    render(<ProductsScreen />);

    await screen.findByText("Bado hakuna bidhaa.");
    expect(screen.queryByRole("link", { name: "Ongeza" })).toBeNull();
  });

  it("says when a product has no price yet, or nothing to sell by", async () => {
    theShopSells({
      "": productsPage([
        productLine({
          name: "Molasses",
          other_names: [],
          unit: null,
          retail: null,
        }),
        productLine({ name: "Sabuni ya mbwa", unit: "Kipande", retail: null }),
      ]),
    });

    render(<ProductsScreen />);

    const [molasses, soap] = await boxes();
    expect(molasses!.textContent).toContain("Bado haina bei");
    expect(soap!.textContent).toContain("Kipande");
    expect(soap!.textContent).toContain("Bado haina bei");
  });

  it("lays the boxes out by the screen's width: one, two or three side by side", async () => {
    // Jack's picture (CAT-3): a phone one under the other, a tablet two, a laptop three. Tailwind's sm (640 px) and lg
    // (1024 px) widths; jsdom draws no layout, so the classes are what can be checked.
    theShopSells({ "": productsPage([productLine()]) });

    render(<ProductsScreen />);

    const list = await screen.findByRole("list");
    expect(list.className).toContain("grid-cols-1");
    expect(list.className).toContain("sm:grid-cols-2");
    expect(list.className).toContain("lg:grid-cols-3");
  });

  it("asks the server once the typing pauses, and keeps the search in the address", async () => {
    theShopSells({
      "": productsPage([productLine()]),
      kupe: productsPage([
        productLine({ name: "Amitraz 12.5% 100 ml", sides: ["Dawa"] }),
      ]),
    });

    render(<ProductsScreen />);
    await boxes();
    for (const typed of ["k", "ku", "kup", "kupe"]) {
      fireEvent.change(searchBox(), { target: { value: typed } });
    }

    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 2 }).textContent).toBe(
        "Amitraz 12.5% 100 ml",
      ),
    );
    // The whole list first, then one question for the four keys.
    expect(searchesAsked()).toEqual(["", "kupe"]);
    expect(window.location.search).toBe("?q=kupe");
  });

  it("writes a search still in its pause before a tapped product opens, and not again after", async () => {
    // An address written while the product's page is on its way makes Next.js throw the opening away: Meneja types pumba,
    // taps it at once, and stays on the list (search-in-address.ts).
    theShopSells({
      "": productsPage([productLine()]),
      pumba: productsPage([productLine()]),
    });
    render(<ProductsScreen />);
    const [box] = await boxes();
    const name = within(box!).getByRole("link", { name: "Pumba ya mahindi" });
    let atTheTap = "";
    name.addEventListener("click", (event) => {
      // The test has no page to open.
      event.preventDefault();
      atTheTap = window.location.search;
    });

    fireEvent.change(searchBox(), { target: { value: "pumba" } });
    fireEvent.click(name);

    expect(atTheTap).toBe("?q=pumba");
    await waitFor(() => expect(searchesAsked()).toEqual(["", "pumba"]));
  });

  it("opens with the search its address holds", async () => {
    // Back from another page, or a link kept: the search is there, and asked at once.
    window.history.replaceState(null, "", "/products/?q=bran");
    theShopSells({ bran: productsPage([productLine()]) });

    render(<ProductsScreen />);

    await boxes();
    expect(searchBox().value).toBe("bran");
    expect(searchesAsked()).toEqual(["bran"]);
  });

  it("takes the search out of the address when the box is emptied", async () => {
    window.history.replaceState(null, "", "/products/?q=bran");
    theShopSells({
      bran: productsPage([productLine()]),
      "": productsPage([productLine(), productLine({ name: "Layers mash" })]),
    });

    render(<ProductsScreen />);
    await boxes();
    fireEvent.change(searchBox(), { target: { value: "" } });

    await waitFor(() => expect(window.location.search).toBe(""));
    await waitFor(async () => expect(await boxes()).toHaveLength(2));
  });

  it("says when the shop has no products yet", async () => {
    theShopSells({});

    render(<ProductsScreen />);

    expect(await screen.findByText("Bado hakuna bidhaa.")).toBeTruthy();
  });

  it("says when nothing matches what was typed", async () => {
    window.history.replaceState(null, "", "/products/?q=jembe");
    theShopSells({});

    render(<ProductsScreen />);

    expect(
      await screen.findByText("Hakuna bidhaa inayolingana na “jembe”."),
    ).toBeTruthy();
  });

  it("says when the products only come close to what was typed", async () => {
    window.history.replaceState(null, "", "/products/?q=pmba");
    theShopSells({ pmba: productsPage([productLine()], { close: true }) });

    render(<ProductsScreen />);

    expect(
      await screen.findByText("Hakuna inayolingana na “pmba”. Zinazokaribia:"),
    ).toBeTruthy();
    expect(await boxes()).toHaveLength(1);
  });

  it("names the search its boxes answer, while a new one is on its way", async () => {
    // "pmba" came close to Pumba; corrected to "pumba", the server takes its time (a demo waking up). Meanwhile Pumba
    // still shows, so the line above it must still say "pmba", never "pumba", which Pumba does match.
    window.history.replaceState(null, "", "/products/?q=pmba");
    answer("GET", ME, { status: 200, body: SELLER });
    answer("GET", PRODUCTS_ROUTE, (request) =>
      new URL(request.url).searchParams.get("q") === "pmba"
        ? Response.json(productsPage([productLine()], { close: true }))
        : new Promise<Response>(() => undefined),
    );

    render(<ProductsScreen />);
    const closeToPmba = "Hakuna inayolingana na “pmba”. Zinazokaribia:";
    await screen.findByText(closeToPmba);
    fireEvent.change(searchBox(), { target: { value: "pumba" } });

    await waitFor(() => expect(searchesAsked()).toContain("pumba"));
    expect(screen.getByText(closeToPmba)).toBeTruthy();
    expect(screen.queryByText(/“pumba”/)).toBeNull();
  });

  it("says it is searching while a new search is on its way, and stops once it comes", async () => {
    // The last answer's boxes stay meanwhile; without a word, a slow answer would look like no answer.
    let answerKupe: (response: Response) => void = () => undefined;
    answer("GET", ME, { status: 200, body: SELLER });
    answer("GET", PRODUCTS_ROUTE, (request) =>
      new URL(request.url).searchParams.get("q") === "kupe"
        ? new Promise<Response>((resolve) => {
            answerKupe = resolve;
          })
        : Response.json(productsPage([productLine()])),
    );

    render(<ProductsScreen />);
    await boxes();
    expect(screen.queryByText("Inatafuta…")).toBeNull();
    fireEvent.change(searchBox(), { target: { value: "kupe" } });

    const searching = await screen.findByText("Inatafuta…");
    expect(searching.getAttribute("role")).toBe("status");
    answerKupe(
      Response.json(
        productsPage([productLine({ name: "Amitraz 12.5% 100 ml" })]),
      ),
    );
    await screen.findByRole("heading", { name: "Amitraz 12.5% 100 ml" });
    expect(screen.queryByText("Inatafuta…")).toBeNull();
  });

  it("shows more with Onyesha zaidi, and moves the keyboard to the first new box", async () => {
    theShopSells({
      "": productsPage([productLine({ name: "Amitraz" })], {
        next: "http://testserver/api/v1/catalog/products/?cursor=two",
      }),
      two: productsPage([productLine({ name: "Bran mix" })]),
    });

    render(<ProductsScreen />);
    await boxes();
    fireEvent.click(screen.getByRole("button", { name: "Onyesha zaidi" }));

    await waitFor(() =>
      expect(document.activeElement?.textContent).toBe("Bran mix"),
    );
    expect(await boxes()).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Onyesha zaidi" })).toBeNull();
  });

  it("puts the keyboard in the search box with /", async () => {
    theShopSells({ "": productsPage([productLine()]) });

    render(<ProductsScreen />);
    await boxes();
    fireEvent.keyDown(document.body, { key: "/" });

    expect(document.activeElement).toBe(searchBox());
  });

  it("shows the server's refusal", async () => {
    answer("GET", ME, { status: 200, body: SELLER });
    answer("GET", PRODUCTS_ROUTE, refusal(403, "permission_denied"));

    render(<ProductsScreen />);

    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("links to Zisizouzwa tena with its count, once the shop has stopped one (CAT-9)", async () => {
    theShopSells({ "": productsPage([productLine()], { stopped: 2 }) });

    render(<ProductsScreen />);

    const link = await screen.findByRole("link", {
      name: "Zisizouzwa tena (2)",
    });
    expect(link.getAttribute("href")).toMatch(/^\/products\/stopped\/?$/);
  });

  it("has no such link while the shop has stopped none (CAT-9)", async () => {
    theShopSells({ "": productsPage([productLine()]) });

    render(<ProductsScreen />);
    await boxes();

    expect(screen.queryByRole("link", { name: /Zisizouzwa tena/ })).toBeNull();
  });

  it("links to Lebo za duka under the search box, for anyone who sees a side (CAT-10)", async () => {
    // A seller sees the shop's Lebo too, as the form shows them; the page holds its buttons for whoever may.
    theShopSells({ "": productsPage([productLine()]) });

    render(<ProductsScreen />);

    const link = await screen.findByRole("link", { name: "Lebo za duka" });
    expect(link.getAttribute("href")).toMatch(/^\/products\/tags\/?$/);
  });
});

describe("Bidhaa after a side's Ondoa", () => {
  it("shows the line it left once, with the keyboard on it", async () => {
    // A side's Ondoa took the product off the last side the person sees (side-sheets.tsx, CAT-11's review).
    leaveNews({
      product: null,
      sentence: "Pumba ya mahindi haiuzwi tena upande wa Vyakula.",
    });
    theShopSells({ "": productsPage([productLine()]) });
    const { unmount } = render(<ProductsScreen />);

    const line = await screen.findByText(
      "Pumba ya mahindi haiuzwi tena upande wa Vyakula.",
    );
    await waitFor(() =>
      expect(line.closest("[tabindex='-1']")).toBe(document.activeElement),
    );
    unmount();
    render(<ProductsScreen />);
    await boxes();
    expect(
      screen.queryByText("Pumba ya mahindi haiuzwi tena upande wa Vyakula."),
    ).toBeNull();
  });

  it("leaves a line for a product's page to that page", async () => {
    leaveNews({
      product: "019a9000-0000-7000-8000-000000000001",
      sentence: "Imebadilishwa.",
    });
    theShopSells({ "": productsPage([productLine()]) });
    render(<ProductsScreen />);

    await boxes();
    expect(screen.queryByText("Imebadilishwa.")).toBeNull();
    forgetNews();
  });
});
