// tag-sheets.test.tsx — Lebo za duka's two Sheets (CAT-10, Jack: "yes this", 17 Dec 2026):
//
//     ←  Lebo za duka                                   [+ Ongeza lebo] → Kundi ● Mnyama · Jina Nguruwe · pig, pigs
//        → "Lebo Nguruwe imeongezwa kwenye Mnyama."
//     Matumizi   Kupe   dawa ya kupe, tick             [Badilisha] → Kundi: Matumizi · Jina · Maneno mengine
//        → "Lebo Kupe imebadilishwa."
//
// And: no group picked is said beside Kundi, nothing sent; a name taken is said beside Jina, the Sheet open; the same
// boxes sent again keep their id; someone else's change first closes the Sheet with the server's words; the demo's
// refusal is said inside the Sheet; who may not has no button.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { shopTags, TAGS_ROUTE } from "@/test/products";
import { render } from "@/test/render";

import { TagsScreen } from "./tags-screen";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";
const MANAGER = whoIsHere([
  { side: DAWA, permissions: ["product.manage"] },
  { side: VYAKULA, permissions: ["product.manage"] },
]);

const KUPE = {
  id: "019a9000-0000-7000-8000-0000000000a4",
  group: "use",
  name: "Kupe",
  synonyms: ["dawa ya kupe", "tick"],
  version: 1,
};
const NGURUWE = {
  id: "019a9000-0000-7000-8000-0000000000a6",
  group: "animal",
  name: "Nguruwe",
  synonyms: ["pig", "pigs"],
  version: 1,
};
const KUPE_ROUTE = `${TAGS_ROUTE}${KUPE.id}/`;

function opened(may: { may_add?: boolean; may_change?: boolean } = {}) {
  answer("GET", ME, { status: 200, body: MANAGER });
  answer("GET", TAGS_ROUTE, { status: 200, body: shopTags([KUPE], may) });
  render(<TagsScreen />);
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

async function openSheet(button: string) {
  fireEvent.click(await screen.findByRole("button", { name: button }));
  return screen.findByRole("dialog");
}

const type = (sheet: HTMLElement, label: string, value: string) =>
  fireEvent.change(within(sheet).getByLabelText(label), { target: { value } });

const save = (sheet: HTMLElement) =>
  fireEvent.click(within(sheet).getByRole("button", { name: "Hifadhi" }));

/** + Ongeza lebo's Sheet, with Nguruwe typed in Mnyama. */
async function nguruweTyped(): Promise<HTMLElement> {
  const sheet = await openSheet("+ Ongeza lebo");
  fireEvent.click(within(sheet).getByRole("radio", { name: "Mnyama" }));
  type(sheet, "Jina", " Nguruwe ");
  type(sheet, "Maneno mengine wanayosema wateja", "pig, pigs, ");
  return sheet;
}

describe("+ Ongeza lebo", () => {
  it("adds Nguruwe in Mnyama with what customers say, and the page shows it", async () => {
    opened();
    answer("POST", TAGS_ROUTE, { status: 201, body: NGURUWE });

    const sheet = await nguruweTyped();
    // The server's list once it is read again, Nguruwe in it.
    answer("GET", TAGS_ROUTE, {
      status: 200,
      body: shopTags([NGURUWE, KUPE]),
    });
    save(sheet);

    expect(
      await screen.findByText("Lebo Nguruwe imeongezwa kwenye Mnyama."),
    ).toBeTruthy();
    const [body] = await sentTo("POST", TAGS_ROUTE);
    expect(body).toEqual({
      id: expect.any(String),
      group: "animal",
      name: "Nguruwe",
      synonyms: ["pig", "pigs"],
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const mnyama = await screen.findByRole("region", { name: "Mnyama" });
    expect(await within(mnyama).findByText("Nguruwe")).toBeTruthy();
  });

  it("says Jaza sehemu hii. beside Kundi when no group is picked, and sends nothing", async () => {
    // The Sheet picks no group for the person: a word in the wrong group is found by the wrong search.
    opened();

    const sheet = await openSheet("+ Ongeza lebo");
    type(sheet, "Jina", "Nguruwe");
    save(sheet);

    expect(await within(sheet).findByText("Jaza sehemu hii.")).toBeTruthy();
    expect(await sentTo("POST", TAGS_ROUTE)).toEqual([]);
  });

  it("says a name the group has beside Jina, and stays open", async () => {
    opened();
    answer(
      "POST",
      TAGS_ROUTE,
      refusal(400, "invalid", {}, { name: ["tag.name_taken"] }),
    );

    const sheet = await openSheet("+ Ongeza lebo");
    fireEvent.click(within(sheet).getByRole("radio", { name: "Matumizi" }));
    type(sheet, "Jina", "KUPE");
    save(sheet);

    expect(
      await within(sheet).findByText(
        "Kundi hili tayari lina lebo yenye jina hili.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("dialog")).toBe(sheet);
  });

  it("sends the same id again for the same boxes, a new one once a box changed", async () => {
    // An answer lost on a slow line: Hifadhi again makes one Nguruwe, not two (ADR-0007).
    opened();
    answer("POST", TAGS_ROUTE, refusal(503, "unavailable"));

    const sheet = await nguruweTyped();
    save(sheet);
    await waitFor(async () =>
      expect(await sentTo("POST", TAGS_ROUTE)).toHaveLength(1),
    );
    save(sheet);
    await waitFor(async () =>
      expect(await sentTo("POST", TAGS_ROUTE)).toHaveLength(2),
    );
    type(sheet, "Jina", "Nguruwe pori");
    save(sheet);
    await waitFor(async () =>
      expect(await sentTo("POST", TAGS_ROUTE)).toHaveLength(3),
    );

    const [first, again, changed] = await sentTo("POST", TAGS_ROUTE);
    expect(again?.id).toBe(first?.id);
    expect(changed?.id).not.toBe(first?.id);
  });

  it("is not there for someone who may not add one", async () => {
    opened({ may_add: false, may_change: false });

    await screen.findByText("Kupe");
    expect(screen.queryByRole("button", { name: "+ Ongeza lebo" })).toBeNull();
  });
});

describe("A lebo's Badilisha", () => {
  it("opens on its name and words, shows its group, and changes them", async () => {
    opened();
    answer("PATCH", KUPE_ROUTE, {
      status: 200,
      body: {
        ...KUPE,
        synonyms: ["dawa ya kupe", "tick", "ticks"],
        version: 2,
      },
    });

    const sheet = await openSheet("Badilisha Kupe");
    expect(
      within(sheet).getByText("Kundi: Matumizi.", { exact: false }),
    ).toBeTruthy();
    expect(within(sheet).queryByRole("radio")).toBeNull();
    expect(
      (within(sheet).getByLabelText("Jina") as HTMLInputElement).value,
    ).toBe("Kupe");
    type(
      sheet,
      "Maneno mengine wanayosema wateja",
      "dawa ya kupe, tick, ticks",
    );
    save(sheet);

    expect(await screen.findByText("Lebo Kupe imebadilishwa.")).toBeTruthy();
    expect(await sentTo("PATCH", KUPE_ROUTE)).toEqual([
      {
        version: 1,
        name: "Kupe",
        synonyms: ["dawa ya kupe", "tick", "ticks"],
      },
    ]);
  });

  it("closes with the server's words when someone else changed it first", async () => {
    opened();
    answer("PATCH", KUPE_ROUTE, refusal(409, "version_conflict"));

    const sheet = await openSheet("Badilisha Kupe");
    type(sheet, "Jina", "Kupee");
    save(sheet);

    expect(
      await screen.findByText(
        "Mtu mwingine amebadilisha hiki wakati huo huo. Fungua upya, kisha ujaribu tena.",
      ),
    ).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("says the demo's refusal inside the Sheet", async () => {
    opened();
    answer("PATCH", KUPE_ROUTE, refusal(400, "demo.tags_fixed"));

    const sheet = await openSheet("Badilisha Kupe");
    save(sheet);

    expect(
      await within(sheet).findByText(
        "Kwenye demo, lebo za mwanzo hazibadilishwi, ili kila mgeni azikute kama zilivyo. Ongeza lebo mpya ujaribu.",
      ),
    ).toBeTruthy();
  });

  it("is not there for someone who may add but not change, as an Order writer on Vyakula alone", async () => {
    opened({ may_add: true, may_change: false });

    expect(
      await screen.findByRole("button", { name: "+ Ongeza lebo" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Badilisha Kupe" })).toBeNull();
  });
});
