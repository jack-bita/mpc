// tags-screen.test.tsx — Lebo za duka (CAT-10): the shop's Lebo in their four groups, Mnyama, Matumizi, Chapa and Aina,
// each lebo with the other words customers say for it, and "Hakuna bado." in a group with none. The Sheets that add
// and change one are tag-sheets.test.tsx's.
import { screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal } from "@/test/fake-server";
import { shopTags, TAGS_ROUTE } from "@/test/products";
import { render } from "@/test/render";

import { TagsScreen } from "./tags-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";

/** Meneja: product.manage on both sides. */
const MANAGER = whoIsHere([
  { side: DAWA, permissions: ["product.manage"] },
  { side: VYAKULA, permissions: ["product.manage"] },
]);

/** The demo shop's Lebo, made up, in the server's order: by the group's code, then by name. */
const DEMO = shopTags([
  {
    id: "019a9000-0000-7000-8000-0000000000a1",
    group: "animal",
    name: "Kuku",
    synonyms: ["chicken", "poultry"],
  },
  {
    id: "019a9000-0000-7000-8000-0000000000a2",
    group: "animal",
    name: "Ng'ombe",
    synonyms: ["cattle", "cow"],
  },
  {
    id: "019a9000-0000-7000-8000-0000000000a3",
    group: "type",
    name: "Madini",
    synonyms: ["mineral"],
  },
  {
    id: "019a9000-0000-7000-8000-0000000000a4",
    group: "use",
    name: "Kupe",
    synonyms: ["dawa ya kupe", "tick"],
  },
  {
    id: "019a9000-0000-7000-8000-0000000000a5",
    group: "use",
    name: "Minyoo",
    synonyms: [],
  },
]);

function opened() {
  answer("GET", ME, { status: 200, body: MANAGER });
  render(<TagsScreen />);
}

/** A group's card, found by its title. */
const group = (name: string) => screen.findByRole("region", { name });

/** The names in a group's card, in the order shown. */
async function namesIn(name: string): Promise<string[]> {
  return within(await group(name))
    .getAllByRole("listitem")
    .map((row) => row.querySelector("[data-tag-name]")?.textContent ?? "");
}

describe("Lebo za duka", () => {
  it("shows the four groups in the books' order", async () => {
    answer("GET", TAGS_ROUTE, { status: 200, body: DEMO });
    opened();

    await group("Mnyama");
    expect(
      screen
        .getAllByRole("heading", { level: 2 })
        .map((title) => title.textContent),
    ).toEqual(["Mnyama", "Matumizi", "Chapa", "Aina"]);
  });

  it("lists each lebo in its group, A to Z, with the words customers say for it", async () => {
    answer("GET", TAGS_ROUTE, { status: 200, body: DEMO });
    opened();

    expect(await namesIn("Mnyama")).toEqual(["Kuku", "Ng'ombe"]);
    expect(await namesIn("Matumizi")).toEqual(["Kupe", "Minyoo"]);
    expect(await namesIn("Aina")).toEqual(["Madini"]);
    const [kupe] = within(await group("Matumizi")).getAllByRole("listitem");
    expect(kupe && within(kupe).getByText("dawa ya kupe, tick")).toBeTruthy();
  });

  it("says Hakuna bado. in a group with none", async () => {
    answer("GET", TAGS_ROUTE, { status: 200, body: DEMO });
    opened();

    const chapa = await group("Chapa");
    expect(within(chapa).getByText("Hakuna bado.")).toBeTruthy();
    expect(within(chapa).queryByRole("listitem")).toBeNull();
  });

  it("says it in every group of a new shop", async () => {
    answer("GET", TAGS_ROUTE, { status: 200, body: shopTags([]) });
    opened();

    await group("Mnyama");
    expect(screen.getAllByText("Hakuna bado.")).toHaveLength(4);
  });

  it("shows the server's refusal when the Lebo can't be read, and no groups", async () => {
    answer("GET", TAGS_ROUTE, refusal(403, "permission_denied"));
    opened();

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByRole("region")).toBeNull();
  });
});
