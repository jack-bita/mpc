// stopped-screen.test.tsx — Zisizouzwa tena (CAT-9): the products the shop stopped selling, newest stop first, each
// with the sides it was sold on, since when and why, its name opening its page, where Rudisha is; Onyesha zaidi for
// more; a line when there are none.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { answer } from "@/test/fake-server";
import { SELLER } from "@/test/products";
import { render } from "@/test/render";

import { StoppedScreen } from "./stopped-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const STOPPED_ROUTE = "/api/v1/catalog/products/stopped/";

/** One line, Pumba unless told otherwise: stopped on 16 Dec 2026, 08:30 in Arusha. */
function line(fields: Record<string, unknown> = {}) {
  return {
    id: "019a9000-0000-7000-8000-00000000aaaa",
    name: "Pumba ya mahindi",
    sides: ["Vyakula"],
    stopped_at: "2026-12-16T05:30:00Z",
    stopped_reason: "Msambazaji ameacha",
    ...fields,
  };
}

/** The pages the server answers, by cursor, "" for the first. */
function theShopStopped(
  pages: Record<string, { next: string | null; results: unknown[] }>,
) {
  answer("GET", ME, { status: 200, body: SELLER });
  answer("GET", STOPPED_ROUTE, (request) => {
    const cursor = new URL(request.url).searchParams.get("cursor") ?? "";
    const page = pages[cursor] ?? { next: null, results: [] };
    return Response.json({ previous: null, ...page });
  });
}

async function lines(): Promise<HTMLElement[]> {
  return within(await screen.findByRole("list")).getAllByRole("listitem");
}

describe("Zisizouzwa tena", () => {
  it("lists each stopped product with its sides, since when and why, its name opening its page", async () => {
    theShopStopped({
      "": {
        next: null,
        results: [
          line(),
          line({
            id: "019a9000-0000-7000-8000-00000000abcd",
            name: "Sabuni ya mbwa",
            sides: ["Dawa"],
            stopped_at: "2026-12-02T07:00:00Z",
            stopped_reason: "Imeisha muda wake sokoni",
          }),
        ],
      },
    });

    render(<StoppedScreen />);

    expect(
      screen.getByRole("heading", { level: 1, name: "Zisizouzwa tena" }),
    ).toBeTruthy();
    const [pumba, soap] = await lines();
    expect(pumba?.textContent).toContain("Vyakula");
    expect(pumba?.textContent).toContain("Tangu 16/12/2026");
    expect(pumba?.textContent).toContain("Msambazaji ameacha");
    expect(soap?.textContent).toContain("Tangu 02/12/2026");
    expect(
      within(pumba as HTMLElement)
        .getByRole("link", { name: "Pumba ya mahindi" })
        .getAttribute("href"),
    ).toMatch(/^\/products\/view\/?\?id=019a9000-0000-7000-8000-00000000aaaa$/);
  });

  it("says so when the shop has stopped none", async () => {
    theShopStopped({ "": { next: null, results: [] } });

    render(<StoppedScreen />);

    expect(
      await screen.findByText("Hakuna bidhaa iliyoachwa kuuzwa."),
    ).toBeTruthy();
  });

  it("shows more with Onyesha zaidi", async () => {
    theShopStopped({
      "": {
        next: "http://testserver/api/v1/catalog/products/stopped/?cursor=two",
        results: [line()],
      },
      two: {
        next: null,
        results: [
          line({
            id: "019a9000-0000-7000-8000-00000000abcd",
            name: "Pumba ya mahindi",
            stopped_reason: "Ya kwanza",
          }),
        ],
      },
    });

    render(<StoppedScreen />);
    await lines();
    fireEvent.click(screen.getByRole("button", { name: "Onyesha zaidi" }));

    await waitFor(async () => expect(await lines()).toHaveLength(2));
    // Two stops of one name, each its own line: the list never marks its place by the name.
    expect((await lines())[1]?.textContent).toContain("Ya kwanza");
    expect(screen.queryByRole("button", { name: "Onyesha zaidi" })).toBeNull();
  });
});
