// flag-page.test.tsx — one flag's own page says what happened, who it names, where and when, opens its tap's day, and
// shows every note (CTRL-4).
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { setLanguage } from "@/i18n/language";
import { whoIsHere } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import { flag, flagNote, flagRoute, JUMA_JOB, REVIEWER } from "@/test/flags";
import { render } from "@/test/render";

import { FlagScreen } from "./flag-page";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const ME = "/api/auth/me/";

type Flag = components["schemas"]["Flag"];
type WhoIsHere = components["schemas"]["WhoIsHere"];

/** Meneja, who may close flags and fix attendance too, as the Manager's role does. */
const MENEJA: WhoIsHere = {
  ...REVIEWER,
  permissions: {
    ...REVIEWER.permissions,
    whole_shop: ["flag.review", "attendance.manage"],
  },
};

/** Meneja who approves pay too: the approval's key and the two of pay, on the whole shop (WAGE-10). */
const APPROVES_PAY: WhoIsHere = {
  ...MENEJA,
  permissions: {
    ...MENEJA.permissions,
    whole_shop: [
      ...MENEJA.permissions.whole_shop,
      "pay.approve",
      "settings.manage",
      "staff.manage",
    ],
  },
};

/** The page of `one`, as `me` sees it. */
function show(one: Flag, me: WhoIsHere = MENEJA) {
  answer("GET", ME, { status: 200, body: me });
  answer("GET", flagRoute(one.id), { status: 200, body: one });
  return render(<FlagScreen id={one.id} />);
}

/** What a detail says, by its name: "Upande" → "Dawa". */
function detail(name: string): string | null {
  const label = screen.queryByText(name);
  return label?.nextElementSibling?.textContent ?? null;
}

describe("one flag's page", () => {
  it("says what happened, who it names, where, which laptop and when", async () => {
    show(flag());

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Alisimamishwa au aliondoka, lakini alibonyeza",
      }),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "Juma alibonyeza Ingia kazini akiwa amesimamishwa, au baada ya kuondoka kazini.",
      ),
    ).toBeTruthy();
    expect(detail("Anayetajwa")).toBe("Juma");
    expect(detail("Upande")).toBe("Dawa");
    expect(detail("Kompyuta")).toBe("Laptop Dawa");
    // By the laptop's clock, in the shop's zone; and when the server found it, when the laptop next had a network.
    expect(detail("Lini (kwa saa ya kompyuta)")).toBe(
      "Jumapili 22/11/2026, saa 07:52 asubuhi",
    );
    expect(detail("Mfumo uliona")).toBe(
      "Jumatatu 23/11/2026, saa 09:10 asubuhi",
    );
    expect(detail("Hali")).toBe("Inasubiri");
    // Nothing a rescue file would say.
    expect(detail("Iliandikwa kwenye")).toBeNull();
    expect(detail("Faili lilipakiwa na")).toBeNull();
  });

  it("opens the tap's day for whoever may fix attendance, and offers it to nobody else", async () => {
    const { unmount } = show(flag());
    const link = await screen.findByRole("link", { name: "Fungua siku yake" });
    expect(link.getAttribute("href")).toMatch(
      new RegExp(
        `^/attendance-month/worker/?\\?staff=${JUMA_JOB}&month=2026-11&day=2026-11-22$`,
      ),
    );
    unmount();

    // flag.review without attendance.manage: the month's routes would refuse them.
    show(flag(), REVIEWER);
    await screen.findByText("Hali");
    expect(screen.queryByRole("link", { name: "Fungua siku yake" })).toBeNull();
  });

  it("opens a late tap's worker's pay to correct, for whoever approves pay (WAGE-10)", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    // Wednesday 2 December 2026 in Arusha.
    vi.setSystemTime(new Date("2026-12-02T06:14:00Z"));
    try {
      const late = flag({
        kind: "late_record",
        tap: { staff: JUMA_JOB, kind: "in", day: "2026-11-30", time: "07:20" },
      });
      const { unmount } = show(late, APPROVES_PAY);
      const link = await screen.findByRole("link", {
        name: "Ongeza marekebisho",
      });
      expect(link.getAttribute("href")).toMatch(
        new RegExp(
          `^/pay/worker/?\\?staff=${JUMA_JOB}&month=2026-12&marekebisho=ongeza$`,
        ),
      );
      unmount();

      // Whoever may close flags, and fix attendance, but not approve pay: no way to correct it from here.
      const second = show(late);
      await screen.findByText("Hali");
      expect(
        screen.queryByRole("link", { name: "Ongeza marekebisho" }),
      ).toBeNull();
      second.unmount();

      // Their own late tap: nobody corrects their own pay (Jack: A), so no way there from here (the review).
      const own = show({ ...late, names_you: true }, APPROVES_PAY);
      await screen.findByText("Hali");
      expect(
        screen.queryByRole("link", { name: "Ongeza marekebisho" }),
      ).toBeNull();
      own.unmount();

      // A flag of another kind about a tap: its day alone.
      show(flag({ kind: "unverified_time" }), APPROVES_PAY);
      await screen.findByText("Hali");
      expect(
        screen.queryByRole("link", { name: "Ongeza marekebisho" }),
      ).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("offers no day for a flag about no tap", async () => {
    show(flag({ kind: "device_gap", tap: null, people: [] }));

    await screen.findByText("Hali");
    expect(screen.queryByRole("link", { name: "Fungua siku yake" })).toBeNull();
  });

  it.each<[string, Partial<Flag>, string]>([
    [
      "a tap with no time to trust",
      { kind: "unverified_time", people: ["Neema", "Asha"] },
      "Neema alibonyeza Ingia kazini kwenye kompyuta ambayo saa yake haikuaminika, kwa hiyo saa halisi haijulikani.",
    ],
    [
      "a Toka while suspended",
      {
        tap: { staff: JUMA_JOB, kind: "out", day: "2026-11-22", time: "07:52" },
      },
      "Juma alibonyeza Toka kazini akiwa amesimamishwa, au baada ya kuondoka kazini.",
    ],
    [
      "another record while suspended",
      { tap: null },
      "Juma aliandika kumbukumbu akiwa amesimamishwa, au baada ya kuondoka kazini.",
    ],
    [
      "a file loaded while suspended",
      {
        loaded_by: "Juma",
        brought_from: "Laptop Vyakula",
        about_loading: true,
      },
      "Juma alipakia faili la kumbukumbu akiwa amesimamishwa, au baada ya kuondoka kazini.",
    ],
    [
      // Two people of one nickname, or one who loaded their own: the server tells them apart, never the names.
      "a tap in a file loaded by someone of the same nickname",
      { loaded_by: "Juma", brought_from: "Laptop Vyakula" },
      "Juma alibonyeza Ingia kazini akiwa amesimamishwa, au baada ya kuondoka kazini.",
    ],
    [
      // WAGE-10: its day and its minute by the time the server trusts, never the laptop's own clock, 20 minutes slow
      // here (WAGE-10's review); and sent when the server saw it, both on the shop's clock.
      "a tap that came after its day's pay was approved",
      {
        kind: "late_record",
        tap: { staff: JUMA_JOB, kind: "in", day: "2026-11-30", time: "07:20" },
        made_at: "2026-11-30T04:00:00Z",
        raised_at: "2026-12-02T06:14:00Z",
      },
      "Juma alibonyeza Ingia kazini Jumatatu 30/11, saa 07:20 asubuhi, lakini kompyuta iliituma Jumatano 02/12, baada ya malipo ya Novemba kuidhinishwa. Haikuhesabiwa kwenye malipo yake.",
    ],
    [
      // Its time not trusted: no minute said, as the server knows none it can stand by.
      "a tap whose time isn't trusted that came after its pay was approved",
      {
        kind: "late_record",
        tap: { staff: JUMA_JOB, kind: "in", day: "2026-11-30", time: null },
        made_at: "2026-11-30T04:00:00Z",
        raised_at: "2026-12-02T06:14:00Z",
      },
      "Juma alibonyeza Ingia kazini Jumatatu 30/11, lakini kompyuta iliituma Jumatano 02/12, baada ya malipo ya Novemba kuidhinishwa. Haikuhesabiwa kwenye malipo yake.",
    ],
    [
      "another record that came after its pay was approved",
      { kind: "late_record", tap: null },
      "Juma aliandika kumbukumbu iliyofika baada ya malipo kuidhinishwa, kwa hiyo haikuhesabiwa kwenye malipo yake.",
    ],
    [
      // SALE-15 (Jack: B): the sale kept at the laptop's 61,460, the server's own 61,459 beside it, a shilling apart.
      "a sale whose laptop total isn't the server's",
      {
        kind: "total_mismatch",
        tap: null,
        receipt: "D1-0012",
        expected: "61459.000",
        actual: "61460.000",
        difference: "1.000",
      },
      "Kompyuta ilihesabu risiti D1-0012 kuwa TSh 61,460, lakini seva ilihesabu TSh 61,459: tofauti ya TSh 1. Mauzo yamehifadhiwa kama kompyuta ilivyohesabu, kwa sababu ndiyo pesa aliyolipa mteja.",
    ],
    [
      "a sale of a product no longer sold, or not on its side",
      { kind: "not_for_sale", tap: null, people: ["Asha"], receipt: "D1-0012" },
      "Asha aliuza, kwenye risiti D1-0012, bidhaa isiyouzwa tena, au isiyouzwa upande huu. Mauzo yamehifadhiwa, kwa sababu pesa ilishalipwa.",
    ],
    [
      "a sale below the lowest price",
      { kind: "below_floor", tap: null, people: ["Asha"], receipt: "D1-0012" },
      "Asha aliuza, kwenye risiti D1-0012, kwa bei chini ya bei ya chini kabisa, bila meneja kukubali. Mauzo yamehifadhiwa, kwa sababu pesa ilishalipwa.",
    ],
    [
      // CASH-1: two laptops of one side, both offline. The first amount to reach the server stands, and each is said
      // with whose it is, so the manager knows whom to ask about which.
      "a drawer opened on two laptops by two people",
      {
        kind: "drawer_conflict",
        tap: null,
        people: ["Asha", "Neema"],
        drawer_day: "2026-12-19",
        expected: "20000.000",
        actual: "25000.000",
        difference: "5000.000",
      },
      "Droo ilifunguliwa mara mbili Jumamosi 19/12: Asha aliandika TSh 20,000, na Neema aliandika TSh 25,000. Imehifadhiwa TSh 20,000, kwa sababu ilifika kwanza.",
    ],
    [
      // The server names her once: said as one person's two amounts, never "Asha … and Asha".
      "a drawer opened twice by the same person",
      {
        kind: "drawer_conflict",
        tap: null,
        people: ["Asha"],
        drawer_day: "2026-12-19",
        expected: "20000.000",
        actual: "0.000",
        difference: "-20000.000",
      },
      "Asha alifungua droo mara mbili Jumamosi 19/12: aliandika TSh 20,000, kisha TSh 0. Imehifadhiwa TSh 20,000, kwa sababu ilifika kwanza.",
    ],
    [
      "a record by someone with no key",
      { kind: "permission_break", tap: null },
      "Juma aliandika kumbukumbu ambayo hana ruhusa ya kuiandika.",
    ],
    [
      "a file loaded by someone with no key",
      { kind: "permission_break", loaded_by: "Juma", about_loading: true },
      "Juma alipakia faili la kumbukumbu bila ruhusa.",
    ],
    [
      "missing records",
      {
        kind: "device_gap",
        people: [],
        tap: null,
        expected: "42.000",
        actual: "45.000",
        difference: "3.000",
      },
      "Kompyuta hii ilituma kumbukumbu namba 45, lakini seva ilisubiri namba 42. Zinazokosekana: 3.",
    ],
    [
      "numbers gone back",
      {
        kind: "device_gap",
        people: [],
        tap: null,
        expected: "43.000",
        actual: "1.000",
        difference: "-42.000",
      },
      "Namba za kumbukumbu za kompyuta hii zimerudi nyuma: seva ilisubiri namba 43, ikaja namba 1.",
    ],
    [
      "a refused record",
      { kind: "invalid_document", tap: null, refused_for: "id.taken" },
      "Seva haikuweza kuhifadhi kumbukumbu iliyotumwa na kompyuta hii.",
    ],
    [
      "a kind newer than the app",
      { kind: "negative_stock", tap: null },
      "Mfumo umeona tofauti ambayo toleo hili la programu halijui kuieleza.",
    ],
  ])("says %s in a sentence", async (_, fields, sentence) => {
    show(flag(fields));

    expect(await screen.findByText(sentence)).toBeTruthy();
  });

  it.each([
    ["document.type_unknown", "Seva haipokei aina hii ya kumbukumbu."],
    // Its shape was wrong, the push's own code for it: no box to look at, as a form's words would say.
    ["invalid", "Baadhi ya taarifa za kumbukumbu hii si sahihi."],
    // Nothing to try again: the record is refused for good.
    [
      "id.taken",
      "Seva ina kumbukumbu nyingine yenye namba hii ya utambulisho.",
    ],
    // A code newer than the app: named, so the manager can still look it up.
    ["sale.some_new_rule", "Seva imeikataa. Msimbo: sale.some_new_rule"],
  ])(
    "says why the server refused a record for %s, in a record's words, never a form's",
    async (code, words) => {
      show(flag({ kind: "invalid_document", tap: null, refused_for: code }));

      expect(await screen.findByText(`Kwa nini: ${words}`)).toBeTruthy();
    },
  );

  it("says where a rescued record was made, and who loaded its file", async () => {
    show(flag({ brought_from: "Laptop Vyakula", loaded_by: "Asha" }));

    await screen.findByText("Hali");
    expect(detail("Kompyuta")).toBe("Laptop Dawa");
    expect(detail("Iliandikwa kwenye")).toBe("Laptop Vyakula");
    expect(detail("Faili lilipakiwa na")).toBe("Asha");
    // Loaded by Asha, and about Juma's own record: the sentence is his.
    expect(screen.getByText(/^Juma alibonyeza Ingia kazini/)).toBeTruthy();
  });

  it("names everyone it names, and leaves out what it doesn't know", async () => {
    const { unmount } = show(
      flag({ people: ["Neema", "Asha"], side: null, kind: "unverified_time" }),
    );
    await screen.findByText("Hali");
    expect(detail("Wanaotajwa")).toBe("Neema na Asha");
    expect(detail("Upande")).toBe("Duka zima");
    unmount();

    show(
      flag({
        kind: "device_gap",
        people: [],
        tap: null,
        device: null,
        made_at: null,
        expected: "42.000",
        actual: "43.000",
        difference: "1.000",
      }),
    );
    await screen.findByText("Hali");
    for (const unknown of [
      "Anayetajwa",
      "Wanaotajwa",
      "Kompyuta",
      "Lini (kwa saa ya kompyuta)",
    ])
      expect(detail(unknown)).toBeNull();
  });

  it("says a moment on the shop's own calendar", async () => {
    // 00:30 on Monday in Arusha, Sunday still in UTC: the weekday, the date and the time are all the shop's.
    show(flag({ made_at: "2026-11-22T21:30:00Z" }));

    await screen.findByText("Hali");
    expect(detail("Lini (kwa saa ya kompyuta)")).toBe(
      "Jumatatu 23/11/2026, saa 00:30 usiku",
    );
  });

  it("speaks English to someone who chose it", async () => {
    setLanguage("en");
    show(flag());

    expect(
      await screen.findByText(
        "Juma tapped Clock in while suspended, or after leaving the job.",
      ),
    ).toBeTruthy();
    expect(detail("When (by the laptop's clock)")).toBe(
      "Sunday 22/11/2026, 07:52",
    );
  });
});

describe("its notes", () => {
  it("shows each one's words, what it did, who wrote it and when, oldest first", async () => {
    show(
      flag({
        status: "resolved",
        notes: [
          flagNote(),
          flagNote({
            step: "resolved",
            text: "Nimezungumza naye.",
            by: "Baba",
            at: "2026-11-24T14:30:00Z",
          }),
        ],
      }),
    );

    const notes = await screen.findByRole("region", { name: "Maelezo (2)" });
    const [first, second] = within(notes).getAllByRole("listitem");
    expect(
      within(first!).getByText("Alikuja kuchukua vitu vyake tu."),
    ).toBeTruthy();
    expect(
      within(first!).getByText(
        "Imeelezwa · Neema · Jumatatu 23/11/2026, saa 09:10 asubuhi",
      ),
    ).toBeTruthy();
    expect(within(second!).getByText("Nimezungumza naye.")).toBeTruthy();
    expect(
      within(second!).getByText(
        "Imetatuliwa · Baba · Jumanne 24/11/2026, saa 17:30 jioni",
      ),
    ).toBeTruthy();
  });

  it("says the system's own note in the reader's language, by the system", async () => {
    show(
      flag({
        kind: "device_gap",
        people: [],
        tap: null,
        status: "resolved",
        notes: [
          flagNote({
            step: "resolved",
            text: "flag.device_gap_filled",
            by: null,
          }),
        ],
      }),
    );

    expect(
      await screen.findByText("Kumbukumbu zote zilizokosekana zimefika."),
    ).toBeTruthy();
    expect(screen.getByText(/^Imetatuliwa · Mfumo · /)).toBeTruthy();
  });

  it("never reads a person's words as a code of the system's", async () => {
    show(flag({ notes: [flagNote({ text: "flag.device_gap_filled" })] }));

    expect(await screen.findByText("flag.device_gap_filled")).toBeTruthy();
  });

  it("says so when nothing was written", async () => {
    show(flag());

    expect(await screen.findByText("Bado hakuna maelezo.")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Maelezo (0)" })).toBeTruthy();
  });
});

describe("with no flag to show", () => {
  it("says so for an address that names none, and asks for none", async () => {
    answer("GET", ME, { status: 200, body: REVIEWER });

    render(<FlagScreen id={null} />);

    expect(
      await screen.findByText("Hakuna tofauti iliyochaguliwa."),
    ).toBeTruthy();
    // Once the page knows who is here, it waits for nothing.
    await waitFor(() =>
      expect(screen.queryByText("Subiri kidogo…")).toBeNull(),
    );
    expect(sent.every((request) => request.url.endsWith(ME))).toBe(true);
  });

  it("shows the server's refusal for one the person may not close", async () => {
    answer("GET", ME, { status: 200, body: whoIsHere([]) });
    answer("GET", flagRoute("gone"), refusal(404, "not_found"));

    render(<FlagScreen id="gone" />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText("Subiri kidogo…")).toBeNull();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Tofauti",
    );
  });
});
