// product-page.test.tsx — one product's own page (CAT-4), as Jack drew it:
//
//     ←  Pumba ya mahindi / pumba, bran
//     Taarifa zake          Upande Vyakula · Inahesabiwa kwa kg · Lebo Ng'ombe · Bechi Hapana · Cheti Hapana
//     Vipimo na bei za leo  Mfuko 50 kg cha kwanza  TSh 65,000 · jumla 62,000 · chini 60,000 / Kilo  TSh 1,400
//
// and what it says when there is nothing to show: no id in the address, or "not found" from the server; and Badilisha,
// only for someone who may change it, and only while it is sold (CAT-9).
import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { product, productRoute, SELLER } from "@/test/products";
import { render } from "@/test/render";
import { router } from "@/test/router";

import { leaveNews, peekNews } from "./page-news";
import { ProductScreen } from "./product-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const PUMBA = product();

function thePageIs(body = PUMBA) {
  answer("GET", ME, { status: 200, body: SELLER });
  answer("GET", productRoute(body.id), { status: 200, body });
}

/** Intl puts a no-break space after "TSh": read as a plain one. */
function wordsOf(part: Element | null): string {
  return (part?.textContent ?? "").replace(/ /g, " ");
}

/** Taarifa zake, as label and value pairs. */
async function details(): Promise<[string, string][]> {
  const card = await screen.findByRole("region", { name: "Taarifa zake" });
  return [...card.querySelectorAll("dt")].map((label) => [
    wordsOf(label),
    wordsOf(label.nextElementSibling),
  ]);
}

/** Vipimo na bei za leo, a line per selling unit. */
async function units(): Promise<string[]> {
  const card = await screen.findByRole("region", {
    name: "Vipimo na bei za leo",
  });
  return within(card)
    .getAllByRole("listitem")
    .map((line) => [...line.children].map((part) => wordsOf(part)).join(" | "));
}

describe("a product's page", () => {
  it("shows Pumba as Jack drew it", async () => {
    thePageIs();

    render(<ProductScreen id={PUMBA.id} />);

    expect(await details()).toEqual([
      ["Upande", "Vyakula"],
      ["Inahesabiwa kwa", "kg"],
      ["Lebo", "Ng'ombe"],
      ["Bechi na tarehe", "Hapana"],
      ["Cheti cha daktari", "Hapana"],
    ]);
    // The default first, as the server sends them, said so in words; jumla and the floor only where the shop set them;
    // each with its Badilisha, as the person may change it (CAT-11).
    expect(await units()).toEqual([
      "Mfuko 50 kg cha kwanza | TSh 65,000 · jumla 62,000 · chini 60,000 | Badilisha",
      "Kilo | TSh 1,400 | Badilisha",
    ]);
    expect(
      screen.getByRole("heading", { level: 1, name: "Pumba ya mahindi" }),
    ).toBeTruthy();
    expect(screen.getByText("pumba, bran")).toBeTruthy();
  });

  it("says each of the other answers in words: two sides, no tags, litres, yes", async () => {
    thePageIs(
      product({
        name: "Dawa ya minyoo",
        other_names: [],
        base_unit: "L",
        tracks_batches: true,
        prescription_only: true,
        sides: [DAWA, VYAKULA].map(({ id, name }) => ({ id, name })),
        tags: [],
      }),
    );

    render(<ProductScreen id={PUMBA.id} />);

    expect(await details()).toEqual([
      ["Upande", "Dawa, Vyakula"],
      ["Inahesabiwa kwa", "lita"],
      ["Lebo", "Hakuna"],
      ["Bechi na tarehe", "Ndiyo"],
      ["Cheti cha daktari", "Ndiyo"],
    ]);
    // No other names: no grey line under the title.
    expect(screen.queryByText("pumba, bran")).toBeNull();
  });

  it("says when a selling unit has no price today", async () => {
    const [bag] = PUMBA.units;
    thePageIs(
      product({ units: [{ ...bag!, retail: null, jumla: null, floor: null }] }),
    );

    render(<ProductScreen id={PUMBA.id} />);

    expect(await units()).toEqual([
      "Mfuko 50 kg cha kwanza | Bado haina bei | Badilisha",
    ]);
  });

  it("says when the address names none, and asks nothing of it", async () => {
    answer("GET", ME, { status: 200, body: SELLER });

    render(<ProductScreen id={null} />);

    expect(
      await screen.findByText("Hakuna bidhaa iliyochaguliwa."),
    ).toBeTruthy();
    expect(
      screen.getByRole("heading", { level: 1, name: "Bidhaa" }),
    ).toBeTruthy();
    expect(
      sent.filter((request) => request.url.includes("/catalog/products/")),
    ).toEqual([]);
  });

  it("shows the server's not found: another shop's, or one sold on no side the person sees", async () => {
    answer("GET", ME, { status: 200, body: SELLER });
    answer("GET", productRoute(PUMBA.id), refusal(404, "not_found"));

    render(<ProductScreen id={PUMBA.id} />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Taarifa zake" })).toBeNull();
  });

  it("sends the arrow from a fresh tab to Bidhaa", async () => {
    vi.spyOn(window.history, "length", "get").mockReturnValue(1);
    thePageIs();
    render(<ProductScreen id={PUMBA.id} />);
    await details();

    fireEvent.click(screen.getByRole("button", { name: "Rudi ulipotoka" }));

    expect(router.push).toHaveBeenCalledWith("/products/");
    vi.restoreAllMocks();
  });

  it("shows the line Bidhaa mpya left, with the keyboard on it, once (CAT-4)", async () => {
    leaveNews({ product: PUMBA.id, sentence: "Pumba ya mahindi imeongezwa." });
    thePageIs();

    const { unmount } = render(<ProductScreen id={PUMBA.id} />);

    const line = await screen.findByText("Pumba ya mahindi imeongezwa.");
    await vi.waitFor(() =>
      expect(document.activeElement?.contains(line)).toBe(true),
    );
    // Spent: the page opened again says nothing.
    expect(peekNews()).toBeNull();
    unmount();
    thePageIs();
    render(<ProductScreen id={PUMBA.id} />);
    await details();
    expect(screen.queryByText("Pumba ya mahindi imeongezwa.")).toBeNull();
  });

  it("shows no line left for another product", async () => {
    leaveNews({
      product: "019a9000-0000-7000-8000-00000000ffff",
      sentence: "Chumvi imeongezwa.",
    });
    thePageIs();

    render(<ProductScreen id={PUMBA.id} />);

    await details();
    expect(screen.queryByText("Chumvi imeongezwa.")).toBeNull();
    expect(peekNews()).toBeNull();
  });

  it("offers Badilisha on Taarifa zake to someone who may change it, leading to its own page (CAT-9)", async () => {
    thePageIs();

    render(<ProductScreen id={PUMBA.id} />);

    const card = await screen.findByRole("region", { name: "Taarifa zake" });
    expect(
      within(card)
        .getByRole("link", { name: "Badilisha" })
        .getAttribute("href"),
    ).toMatch(new RegExp(`^/products/edit/?\\?id=${PUMBA.id}$`));
  });

  it("offers no Badilisha to someone the server says may not, nor on a stopped product (CAT-9)", async () => {
    for (const body of [
      product({ may_change: false }),
      product({ status: "archived" }),
    ]) {
      thePageIs(body);
      const { unmount } = render(<ProductScreen id={body.id} />);
      await details();
      expect(screen.queryByRole("link", { name: "Badilisha" })).toBeNull();
      unmount();
    }
  });
});
