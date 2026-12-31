// drawer.test.ts — whether this side's drawer is open today, as the laptop knows it (CASH-1): from the server's list of
// open days, or from the opening typed on this laptop, sent or not; and the opening saved as one document, once.
import { act, renderHook, waitFor } from "@testing-library/react";
import Dexie from "dexie";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveDevice } from "@/features/devices/this-device";
import { DAWA, DAWA_LAPTOP, VYAKULA } from "@/test/devices";
import { DAWA_DRAWER, DAWA_OPENED } from "@/test/shop-lists";

import { DAY_CHECK_EVERY } from "./clock-today";
import type { PaymentAccountRow } from "./db";
import { drawerOf, openDrawer, openingIn, useDrawerToday } from "./drawer";
import { NeverFilled } from "./outbox";
import { LAST_DEVICE_SEQ } from "./sync/meta";
import { shopDatabase } from "./this-shop";

// Fake people's ids: made up.
const ASHA = "019a5e00-0000-7000-8000-0000000000c2";
const JUMA = "019a5e00-0000-7000-8000-0000000000c3";
const DAR = DAWA_LAPTOP.shop.timezone;

const VYAKULA_DRAWER: PaymentAccountRow = {
  ...DAWA_DRAWER,
  id: "019a5e00-0000-7000-8000-0000000000e2",
  name: "Droo ya Vyakula",
  sides: [VYAKULA.id],
};
const MPESA: PaymentAccountRow = {
  ...DAWA_DRAWER,
  id: "019a5e00-0000-7000-8000-0000000000e3",
  kind: "mobile_money",
  name: "Lipa Namba",
  sides: [DAWA.id, VYAKULA.id],
};

/** 07:12 in Arusha on Saturday 19 December, by the laptop's clock: Asha has counted the drawer. */
const MORNING = new Date("2026-12-19T04:12:00Z");

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

/** Asha opens Dawa's drawer with `cash` on this laptop. */
const ashaOpens = (cash = "20000") =>
  openDrawer(db(), DAR, { account: DAWA_DRAWER.id, cash, by: ASHA });

/** The drawer today, as a screen reads it, once its first read is in. */
async function theDrawer() {
  const { result } = renderHook(() => useDrawerToday());
  await waitFor(() => expect(result.current).toBeDefined());
  return result;
}

/** The laptop's one opening, taken by the server: out of the outbox, its copy kept (push.ts). */
async function sent() {
  const [row] = await db().outbox.toArray();
  const [document] = await db().documents.toArray();
  if (row === undefined || document === undefined)
    throw new Error("nothing waits to be sent");
  await db().sent_archive.add({
    ...document,
    device_seq: row.device_seq,
    posted_seq: 130,
    sent_at: "2026-12-19T04:13:00Z",
  });
  await db().outbox.delete(row.id);
}

beforeEach(async () => {
  // The clock, and the minute the day is worked out again at: the test database runs on setImmediate, which must stay
  // real (SYNC-10).
  vi.useFakeTimers({
    shouldAdvanceTime: true,
    toFake: ["Date", "setInterval", "clearInterval"],
  });
  vi.setSystemTime(MORNING);
  saveDevice(DAWA_LAPTOP);
  await db().payment_account.bulkPut([MPESA, VYAKULA_DRAWER, DAWA_DRAWER]);
  await db().meta.put({ key: LAST_DEVICE_SEQ, value: 57 });
});
afterEach(() => {
  vi.useRealTimers();
});

describe("a side's cash drawer", () => {
  it("is the one that serves it, never its Lipa Namba nor the other side's", () => {
    expect(drawerOf([MPESA, VYAKULA_DRAWER, DAWA_DRAWER], DAWA.id)).toBe(
      DAWA_DRAWER.id,
    );
  });

  it("is none where the laptop holds none", () => {
    expect(drawerOf([MPESA, VYAKULA_DRAWER], DAWA.id)).toBeNull();
  });
});

describe("an opening's document", () => {
  it("is read as its drawer and its amount, 0 too", () => {
    expect(
      openingIn({ account: DAWA_DRAWER.id, opening_cash: "20000" }),
    ).toEqual({ account: DAWA_DRAWER.id, cash: "20000" });
    expect(openingIn({ account: DAWA_DRAWER.id, opening_cash: "0" })).toEqual({
      account: DAWA_DRAWER.id,
      cash: "0",
    });
  });

  // A bug's, or a rescue file's: money that can't be written would stop the whole screen (formatMoney throws).
  it.each([
    [null],
    [{}],
    [{ account: DAWA_DRAWER.id }],
    [{ account: DAWA_DRAWER.id, opening_cash: 20000 }],
    [{ account: DAWA_DRAWER.id, opening_cash: "20000.50" }],
    [{ account: DAWA_DRAWER.id, opening_cash: "-1" }],
    [{ account: 7, opening_cash: "20000" }],
  ])("is nothing when damaged: %j", (payload) => {
    expect(openingIn(payload)).toBeNull();
  });
});

describe("this side's drawer today", () => {
  it("is closed while nobody opened it", async () => {
    expect((await theDrawer()).current).toEqual({
      state: "closed",
      account: DAWA_DRAWER.id,
    });
  });

  it("is none on a side with no cash drawer", async () => {
    await db().payment_account.delete(DAWA_DRAWER.id);

    expect((await theDrawer()).current).toEqual({ state: "noDrawer" });
  });

  it("is open once the server says so: the side's other laptop opened it", async () => {
    await db().drawer_session.put({ ...DAWA_OPENED, opened_by: JUMA });

    expect((await theDrawer()).current).toEqual({
      state: "open",
      account: DAWA_DRAWER.id,
      opening: { cash: "20000.00", by: JUMA, at: "2026-12-19T04:12:00Z" },
    });
  });

  it("is known at once from the server's row, with another tab in the middle of a long save", async () => {
    // The sale screen shows nothing until the drawer is known: it must not wait for the laptop's own records, which a
    // save holds, when the server's row already says it is open.
    await db().drawer_session.put(DAWA_OPENED);
    let finish = () => {};
    const writing = db().transaction("rw", db().documents, async () => {
      await db().documents.count();
      await Dexie.waitFor(new Promise<void>((done) => (finish = done)), 20_000);
    });
    try {
      expect((await theDrawer()).current?.state).toBe("open");
    } finally {
      finish();
      await writing;
    }
  });

  it("isn't opened by yesterday's day, still not counted, nor by Vyakula's", async () => {
    await db().drawer_session.bulkPut([
      { ...DAWA_OPENED, business_date: "2026-12-18" },
      {
        ...DAWA_OPENED,
        id: "019a5e00-0000-7000-8000-00000000020c",
        account: VYAKULA_DRAWER.id,
      },
    ]);

    expect((await theDrawer()).current?.state).toBe("closed");
  });

  it("is open the moment this laptop opens it, with no internet", async () => {
    const drawer = await theDrawer();
    expect(drawer.current?.state).toBe("closed");

    await act(ashaOpens);

    await waitFor(() =>
      expect(drawer.current).toEqual({
        state: "open",
        account: DAWA_DRAWER.id,
        opening: {
          cash: "20000",
          by: ASHA,
          at: expect.stringMatching(/^2026-12-19T04:12:/) as string,
        },
      }),
    );
  });

  it("stays open once the opening is sent, before the pull brings the server's row", async () => {
    await ashaOpens();
    await sent();

    expect((await theDrawer()).current?.state).toBe("open");
  });

  it("is what the server kept, when the two laptops both opened it", async () => {
    // Juma's reached the server first with 18,000: that one counts, and a manager looks at the two (drawer_conflict).
    await ashaOpens();
    await db().drawer_session.put({
      ...DAWA_OPENED,
      opening_cash: "18000.00",
      opened_by: JUMA,
    });

    expect((await theDrawer()).current).toMatchObject({
      state: "open",
      opening: { cash: "18000.00", by: JUMA },
    });
  });

  it("is closed again when the server refused the opening, until she opens it again", async () => {
    const first = await ashaOpens();
    expect(first.cash).toBe("20000");
    const [row] = await db().outbox.toArray();
    await db().outbox.update(row?.id ?? "", {
      status: "needs_attention",
      last_error: "invalid",
    });
    const drawer = await theDrawer();
    expect(drawer.current?.state).toBe("closed");

    await act(() => ashaOpens("21000"));

    await waitFor(() =>
      expect(drawer.current).toMatchObject({
        state: "open",
        opening: { cash: "21000" },
      }),
    );
  });

  it("is closed again at the shop's midnight, by itself", async () => {
    // 23:59 in Arusha.
    vi.setSystemTime(new Date("2026-12-19T20:59:30Z"));
    await ashaOpens();
    const drawer = await theDrawer();
    expect(drawer.current?.state).toBe("open");

    await act(() => vi.advanceTimersByTimeAsync(DAY_CHECK_EVERY));

    await waitFor(() => expect(drawer.current?.state).toBe("closed"));
  });

  it("is open for the new day when opened just after midnight, still yesterday in London", async () => {
    vi.setSystemTime(new Date("2026-12-19T21:01:00Z"));
    await ashaOpens();

    expect((await theDrawer()).current?.state).toBe("open");
  });
});

describe("opening the drawer", () => {
  it("saves one document, ready for the push, with the drawer and the amount as text", async () => {
    const opening = await ashaOpens();

    const [document, ...others] = await db().documents.toArray();
    expect(others).toEqual([]);
    expect(document).toMatchObject({
      type: "drawer_opening",
      schema_version: 1,
      created_by: ASHA,
      payload: { account: DAWA_DRAWER.id, opening_cash: "20000" },
    });
    expect(opening).toEqual({
      cash: "20000",
      by: ASHA,
      at: document?.client_time,
    });
    expect(await db().outbox.toArray()).toMatchObject([
      { id: document?.id, device_seq: 58, status: "waiting" },
    ]);
  });

  it("saves nothing when the other laptop's opening came while she typed, and gives that one", async () => {
    await db().drawer_session.put({ ...DAWA_OPENED, opened_by: JUMA });

    expect(await ashaOpens("19500")).toEqual({
      cash: "20000.00",
      by: JUMA,
      at: DAWA_OPENED.opened_at,
    });
    expect(await db().documents.count()).toBe(0);
  });

  it("is refused on a laptop with no first sync yet, which can't number a record", async () => {
    await db().meta.delete(LAST_DEVICE_SEQ);

    await expect(ashaOpens()).rejects.toBeInstanceOf(NeverFilled);
  });
});
