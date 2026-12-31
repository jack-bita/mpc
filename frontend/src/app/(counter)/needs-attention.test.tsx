// needs-attention.test.tsx — the records the server refused, on the counter (SYNC-11, SYNC-8, 03 §6.3): each
// set aside on the laptop, never sent again; the counter names what it was, says why in words of its own for
// each of the server's reasons, and says to tell the manager, as a resend can't mend it.
import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveDevice } from "@/features/devices/this-device";
import { setLanguage } from "@/i18n/language";
import { saveDocument } from "@/offline/outbox";
import { LAST_DEVICE_SEQ } from "@/offline/sync/meta";
import { shopDatabase } from "@/offline/this-shop";
import { DAWA_LAPTOP } from "@/test/devices";
import { swahiliIn } from "@/test/language";
import { staffRow, theLaptopKnows } from "@/test/laptop";
import { render } from "@/test/render";

import { NeedsAttention } from "./needs-attention";

// A seller on the laptop. A fake person.
const ASHA = staffRow(
  "019a5e00-0000-7000-8000-0000000000c2",
  "Asha Mfano",
  "Asha",
);

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

/** Now, as the tests read the warning: 08:10 in Dar on 13 November. */
const NOW = new Date("2026-11-13T05:10:00Z");

/** A record saved on the laptop, by default at 07:55 in Dar that same morning, then refused by the server for
 * `reason`, as the push sets one aside (push.ts). The laptop's clock is back at NOW after. */
async function refused(
  reason: string,
  {
    draft = {
      type: "clock",
      payload: { kind: "in", last_server_time: "2026-11-13T04:00:00Z" },
    },
    at = "2026-11-13T04:55:00Z",
  }: { draft?: { type: string; payload: object }; at?: string } = {},
) {
  vi.setSystemTime(new Date(at));
  const saved = await saveDocument(db(), {
    ...draft,
    schema_version: 1,
    created_by: ASHA.id,
  });
  await db().outbox.update(saved.id, {
    status: "needs_attention",
    last_error: reason,
  });
  vi.setSystemTime(NOW);
  return saved;
}

/** The warning, once its rows are read. */
const theWarning = () =>
  screen.findByRole("alert", { name: "Kumbukumbu zilizokataliwa na seva" });

beforeEach(async () => {
  // The time only: the test database runs on timers that must stay real.
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["Date"] });
  saveDevice(DAWA_LAPTOP);
  await theLaptopKnows(ASHA);
  await db().meta.put({ key: LAST_DEVICE_SEQ, value: 57 });
});
afterEach(() => {
  vi.useRealTimers();
});

describe("the records the server refused", () => {
  it("shows nothing while the server refused nothing", async () => {
    await saveDocument(db(), {
      type: "clock",
      schema_version: 1,
      created_by: ASHA.id,
      payload: { kind: "in", last_server_time: "2026-11-13T04:00:00Z" },
    });
    vi.useRealTimers();

    const { container } = render(<NeedsAttention />);

    // Long enough for its read to land: still nothing.
    await new Promise((done) => setTimeout(done, 50));
    expect(container.textContent).toBe("");
  });

  it("names a refused clock-in, says why, and says to tell the manager", async () => {
    await refused("document.maker_unknown");

    render(<NeedsAttention />);

    const warning = within(await theWarning());
    expect(
      warning.getByText("Asha: Ingia kazini, saa 07:55 asubuhi"),
    ).toBeDefined();
    expect(
      warning.getByText(
        "Aliyeandika kumbukumbu hii hafanyi kazi katika duka hili.",
      ),
    ).toBeDefined();
    expect(warning.getByText("Haitatumwa tena. Mwambie meneja.")).toBeDefined();
  });

  it.each([
    ["document.type_unknown", "Seva haipokei aina hii ya kumbukumbu."],
    [
      "document.version_unknown",
      "Kumbukumbu hii ni ya toleo jingine la programu.",
    ],
    [
      "document.maker_unknown",
      "Aliyeandika kumbukumbu hii hafanyi kazi katika duka hili.",
    ],
    // Its shape was wrong (CTRL-4's review): a form's words, "look at the marked boxes", mark nothing here.
    ["invalid", "Baadhi ya taarifa za kumbukumbu hii si sahihi."],
    [
      "id.taken",
      "Seva ina kumbukumbu nyingine yenye namba hii ya utambulisho.",
    ],
    [
      "document.carried_from_unknown",
      "Kumbukumbu hii inasema imetoka kwenye kompyuta ambayo si nyingine ya duka hili.",
    ],
    [
      "document.loaded_by_unknown",
      "Aliyepakia faili la kumbukumbu hii hafanyi kazi katika duka hili.",
    ],
    // A clock-in whose photo's label the server refused (ATT-3).
    [
      "attachment.not_an_image",
      "Seva haipokei picha ya kumbukumbu hii: si JPEG wala WebP.",
    ],
    [
      "attachment.too_big",
      "Seva haipokei picha ya kumbukumbu hii: ni kubwa kuliko MB 1.",
    ],
    ["attachment.empty", "Seva haipokei picha ya kumbukumbu hii: haina kitu."],
    [
      "attachment.sha256_invalid",
      "Seva haipokei picha ya kumbukumbu hii: alama yake imeharibika.",
    ],
  ])("gives %s words of its own, with no try again", async (code, words) => {
    // The office's sentence for id.taken says "Jaribu tena", which a refused record can't do: it is never
    // sent again.
    await refused(code);

    render(<NeedsAttention />);

    const warning = await theWarning();
    expect(within(warning).getByText(words)).toBeDefined();
    expect(warning.textContent).not.toContain("Jaribu tena");
  });

  it("names a reason it has no words for by the server's code", async () => {
    // A newer server's code, before the laptop's update brings its words.
    await refused("document.something_new");

    render(<NeedsAttention />);

    expect(
      within(await theWarning()).getByText(
        "Seva imeikataa. Msimbo: document.something_new",
      ),
    ).toBeDefined();
  });

  it("names a record of another kind by its number", async () => {
    // A later card's record (a repayment, say): the counter knows only its number on this laptop.
    const saved = await refused("document.type_unknown", {
      draft: { type: "repayment", payload: {} },
    });

    render(<NeedsAttention />);

    expect(
      within(await theWarning()).getByText(
        `Kumbukumbu namba ${saved.device_seq}`,
      ),
    ).toBeDefined();
  });

  it("dates a record refused on another day, so Monday's never reads as today's", async () => {
    // Refused on Monday 10 November, and still on the laptop on Thursday: nothing clears it yet.
    await refused("document.maker_unknown", { at: "2026-11-10T04:55:00Z" });
    const other = await refused("document.type_unknown", {
      draft: { type: "repayment", payload: {} },
      at: "2026-11-10T09:00:00Z",
    });

    render(<NeedsAttention />);

    const warning = within(await theWarning());
    expect(
      warning.getByText("Asha: Ingia kazini, 10/11/2026 saa 07:55 asubuhi"),
    ).toBeDefined();
    expect(
      warning.getByText(`Kumbukumbu namba ${other.device_seq}, 10/11/2026`),
    ).toBeDefined();
  });

  it("names a refused sale by its receipt, its seller, its total and when (SALE-4)", async () => {
    // The paper in the customer's hand says D1-0012: the manager finds the sale by it. One made today, one on Monday.
    const sale = (number: string) => ({
      type: "sale",
      payload: { number, total: "67800.00" },
    });
    await refused("document.maker_unknown", {
      draft: sale("D1-0011"),
      at: "2026-11-10T09:00:00Z",
    });
    await refused("document.maker_unknown", { draft: sale("D1-0012") });

    render(<NeedsAttention />);

    const rows = within(await theWarning())
      .getAllByRole("listitem")
      .map((row) => row.firstChild?.textContent?.replace(/\s+/g, " "));
    expect(rows).toEqual([
      "Asha: Mauzo, risiti D1-0011, TSh 67,800, 10/11/2026 saa 12:00 mchana",
      "Asha: Mauzo, risiti D1-0012, TSh 67,800, saa 07:55 asubuhi",
    ]);
  });

  it("names a refused opening of the drawer by who, how much and when (CASH-1)", async () => {
    // One of this morning, one of Monday's: the manager finds whose count never reached the drawer's day.
    const opening = (cash: string) => ({
      type: "drawer_opening",
      payload: {
        account: "019a5e00-0000-7000-8000-0000000000e1",
        opening_cash: cash,
      },
    });
    await refused("document.maker_unknown", {
      draft: opening("15000"),
      at: "2026-11-10T04:12:00Z",
    });
    await refused("document.maker_unknown", { draft: opening("20000") });
    // A damaged one, whose amount can't be written, still shows, by its number.
    const damaged = await refused("invalid", { draft: opening("elfu") });

    render(<NeedsAttention />);

    const rows = within(await theWarning())
      .getAllByRole("listitem")
      .map((row) => row.firstChild?.textContent?.replace(/\s+/g, " "));
    expect(rows).toEqual([
      "Asha: Kufungua droo, TSh 15,000, 10/11/2026 saa 07:12 asubuhi",
      "Asha: Kufungua droo, TSh 20,000, saa 07:55 asubuhi",
      `Kumbukumbu namba ${damaged.device_seq}`,
    ]);
  });

  it.each([
    ["no number", { total: "67800.00" }],
    ["a total that is no amount", { number: "D1-0012", total: "elfu" }],
    ["a total with cents", { number: "D1-0012", total: "67800.50" }],
    ["a total no column holds", { number: "D1-0012", total: "1234567890123" }],
  ])("names a damaged sale, %s, by its number here", async (_, payload) => {
    // A bug's record, or a rescue file's: the warning must still show, as it is the only word of it.
    const saved = await refused("invalid", {
      draft: { type: "sale", payload },
    });

    render(<NeedsAttention />);

    expect(
      within(await theWarning()).getByText(
        `Kumbukumbu namba ${saved.device_seq}`,
      ),
    ).toBeDefined();
  });

  it("names someone no longer on the laptop's list as an unknown worker", async () => {
    await refused("document.maker_unknown");
    await db().staff.delete(ASHA.id);

    render(<NeedsAttention />);

    expect(
      within(await theWarning()).getByText(
        "Mfanyakazi asiyejulikana: Ingia kazini, saa 07:55 asubuhi",
      ),
    ).toBeDefined();
  });

  it("speaks English, with no Swahili left", async () => {
    await refused("id.taken");
    setLanguage("en");

    const { container } = render(<NeedsAttention />);

    expect(
      await screen.findByRole("alert", { name: "Records the server refused" }),
    ).toBeDefined();
    expect(screen.getByText("Asha: Clock in, at 07:55")).toBeDefined();
    expect(swahiliIn(container)).toEqual([]);
  });
});
