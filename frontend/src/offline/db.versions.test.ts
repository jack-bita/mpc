// db.versions.test.ts — a version bump runs its upgrade (SYNC-6, 03 §6.1): a laptop full of unsent work
// moves up to the next version without losing a row, and an old version is never edited.
import Dexie, { type Transaction } from "dexie";
import { afterEach, describe, expect, it } from "vitest";

import {
  databaseName,
  openShopDatabase,
  VERSIONS,
  type ShopDatabase,
  type Version,
} from "./db";

import { needsBootstrap } from "./sync/bootstrap";
import {
  CURSOR,
  LAST_DEVICE_SEQ,
  readCursor,
  REFILL_NEEDED,
} from "./sync/meta";

import type { components } from "@/api/schema";
import { DAWA_OPENED, PUMBA, PUMBA_STOCK } from "@/test/shop-lists";

const MPC = "0192f000-0000-7000-8000-000000000001";

const ASHA: components["schemas"]["StaffRecord"] = {
  id: "0192f000-0000-7000-8000-0000000000a1",
  full_name: "Asha Mollel",
  display_name: "Asha",
  photo: null,
  status: "active",
  pin_changed_at: null,
  language: "sw",
  font: "default",
  permissions: { every_side: [], sides: [] },
};

// A pretend later card: the version after the real ones adds a `debts` drawer, and its upgrade gives every
// staff member a line owing nothing. Real later versions are added to VERSIONS in db.ts; this one lives only
// in the test. It counts its runs, so a test can see it ran once, or not at all.
const NEXT = VERSIONS.length + 1;
let upgradesRun = 0;
const LATER: Version = {
  version: NEXT,
  stores: { debts: "id" },
  upgrade: async (tx: Transaction) => {
    upgradesRun += 1;
    const staff = await tx.table("staff").toArray();
    await tx
      .table("debts")
      .bulkAdd(staff.map((person) => ({ id: person.id, owes: "0" })));
  },
};

const opened: ShopDatabase[] = [];
function open(versions: readonly Version[]): ShopDatabase {
  const db = openShopDatabase(MPC, versions);
  opened.push(db);
  return db;
}
afterEach(async () => {
  for (const db of opened.splice(0)) db.close();
  await Dexie.delete(databaseName(MPC));
  upgradesRun = 0;
});

describe("the device database's versions", () => {
  it("numbers its versions 1, 2, 3… with no gap", () => {
    expect(VERSIONS.map((step) => step.version)).toEqual(
      VERSIONS.map((_, index) => index + 1),
    );
  });

  it("keeps version 1 exactly as it is", () => {
    // A laptop already on version 1 never reads it again: a drawer or search key added here would
    // reach only new laptops, and the old ones would fail at the first read of it. Never change this
    // test to make it pass; add a new version to VERSIONS instead (sync rules).
    expect(VERSIONS[0]).toEqual({
      version: 1,
      stores: {
        meta: "key",
        side: "id",
        payment_account: "id",
        staff: "id",
        setting: "id, key",
        setting_keys: "key",
        pin_checks: "staff_id",
        documents: "id, type, [type+client_time]",
        outbox: "id, &device_seq, [status+device_seq]",
        pending_effects: "id, document_id, posted_seq",
        sent_archive: "id, sent_at, device_seq",
      },
    });
  });

  it("keeps version 2 exactly as it is: the offline periods' drawer", () => {
    // The same rule as version 1's, now that laptops have moved up to it (SYNC-14).
    expect(VERSIONS[1]).toEqual({ version: 2, stores: { outages: "id" } });
  });

  it("keeps version 3 exactly as it is: the photos' drawer", () => {
    // The same rule again, once laptops have moved up to it (CTRL-6).
    expect(VERSIONS[2]).toEqual({
      version: 3,
      stores: {
        attachment_files: "id, document_id, [state+device_seq]",
        attachment_bytes: "id",
      },
    });
  });

  it("keeps version 4 exactly as it is: the workers' photos' drawer", () => {
    // The same rule again, once laptops have moved up to it (PPL-14).
    expect(VERSIONS[3]).toEqual({ version: 4, stores: { staff_photos: "id" } });
  });

  it("keeps version 5's drawers as they are: the product list", () => {
    // CAT-6. Its upgrade is checked by what it does, below.
    expect(VERSIONS[4]?.version).toBe(5);
    expect(VERSIONS[4]?.stores).toEqual({
      tag: "id",
      product: "id, *barcodes",
      product_side: "id, product",
      product_tag: "id, product, tag",
      selling_unit: "id, product, barcode",
      price: "id, selling_unit",
    });
  });

  it("keeps version 6's drawers as they are: the stock", () => {
    // STK-2. Its upgrade is checked by what it does, below.
    expect(VERSIONS[5]?.version).toBe(6);
    expect(VERSIONS[5]?.stores).toEqual({
      batch: "id, product",
      stock_balance: "id, [product+side], batch",
    });
  });

  it("keeps version 7's drawer as it is: the pending effects, found by product and side", () => {
    // SALE-4. What it does to a laptop's rows is checked below.
    expect(VERSIONS[6]).toEqual({
      version: 7,
      stores: {
        pending_effects: "id, document_id, posted_seq, [product+side]",
      },
    });
  });

  it("keeps version 8's drawer as it is: the open cash drawers", () => {
    // CASH-1. Its upgrade is checked by what it does, below.
    expect(VERSIONS[7]?.version).toBe(8);
    expect(VERSIONS[7]?.stores).toEqual({
      drawer_session: "id, [account+business_date]",
    });
  });

  it("moves a laptop at version 1 up to version 2 with every row kept", async () => {
    // The Dawa laptop, before SYNC-14, with a clock-in still waiting: the new drawer comes, empty, and
    // nothing it held is lost.
    const before = open(VERSIONS.slice(0, 1));
    await before.staff.put(ASHA);
    await before.outbox.add({
      id: "0192f000-0000-7000-8000-0000000000d1",
      type: "clock",
      device_seq: 58,
      status: "waiting",
      attempts: 0,
      last_error: null,
    });
    before.close();

    const after = open(VERSIONS.slice(0, 2));
    await after.open();

    expect(after.verno).toBe(2);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await after.outbox.count()).toBe(1);
    expect(await after.outages.count()).toBe(0);
  });

  it("moves a laptop at version 2 up to version 3 with every row kept", async () => {
    // The Dawa laptop before CTRL-6, with a clock-in still waiting and an offline period not yet sent: the
    // photos' drawer comes, empty, and nothing it held is lost.
    const before = open(VERSIONS.slice(0, 2));
    await before.staff.put(ASHA);
    await before.outbox.add({
      id: "0192f000-0000-7000-8000-0000000000d1",
      type: "clock",
      device_seq: 58,
      status: "waiting",
      attempts: 0,
      last_error: null,
    });
    await before.outages.add({
      id: "0192f000-0000-7000-8000-0000000000e1",
      started_at: "2026-11-17T05:00:00.000Z",
      ended_at: "2026-11-17T06:00:00.000Z",
      seen_at: "2026-11-17T06:00:00.000Z",
      end_unknown: false,
    });
    before.close();

    const after = open(VERSIONS.slice(0, 3));
    await after.open();

    expect(after.verno).toBe(3);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await after.outbox.count()).toBe(1);
    expect(await after.outages.count()).toBe(1);
    expect(await after.attachment_files.count()).toBe(0);
    expect(await after.attachment_bytes.count()).toBe(0);
  });

  it("moves a laptop at version 3 up to version 4 with every row kept, and its cursor", async () => {
    // The Dawa laptop before PPL-14, updated in the morning with no internet: the faces' drawer comes, empty, and
    // everything it held is there. Its cursor above all: the tiles wait for a first sync on a laptop with none
    // (staff-picker.tsx), so one that lost its cursor here would let nobody in until the internet came back.
    const before = open(VERSIONS.slice(0, 3));
    await before.staff.put(ASHA);
    await before.meta.put({ key: CURSOR, value: 120 });
    await before.attachment_bytes.add({
      id: "0192f000-0000-7000-8000-0000000000f1",
      bytes: new ArrayBuffer(8),
    });
    before.close();

    const after = open(VERSIONS.slice(0, 4));
    await after.open();

    expect(after.verno).toBe(4);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await readCursor(after)).toBe(120);
    expect(await after.attachment_bytes.count()).toBe(1);
    expect(await after.staff_photos.count()).toBe(0);
  });

  it("moves a laptop at version 4 up to version 5 with its unsent work and cursor kept, and fills it again", async () => {
    // The Dawa laptop before CAT-6, past change 120, with a clock-in still waiting. Its cursor may be past the
    // product list's lines, which no laptop kept then, so they would never come: the upgrade leaves a note, and
    // the next sync bootstraps, bringing every product. Nothing made here is lost meanwhile, and the cursor
    // stays, so the PIN tiles still show on a morning with no internet (CAT-6's review).
    const before = open(VERSIONS.slice(0, 4));
    await before.staff.put(ASHA);
    await before.meta.bulkPut([
      { key: CURSOR, value: 120 },
      { key: LAST_DEVICE_SEQ, value: 58 },
    ]);
    await before.outbox.add({
      id: "0192f000-0000-7000-8000-0000000000d1",
      type: "clock",
      device_seq: 58,
      status: "waiting",
      attempts: 0,
      last_error: null,
    });
    before.close();

    const after = open(VERSIONS.slice(0, 5));
    await after.open();

    expect(after.verno).toBe(5);
    expect(await readCursor(after)).toBe(120);
    expect(await after.meta.get(REFILL_NEEDED)).toEqual({
      key: REFILL_NEEDED,
      value: 5,
    });
    expect(await needsBootstrap(after)).toBe(true);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await after.outbox.count()).toBe(1);
    expect((await after.meta.get(LAST_DEVICE_SEQ))?.value).toBe(58);
    expect(await after.product.count()).toBe(0);
  });

  it("moves a laptop at version 5 up to version 6 with its unsent work and cursor kept, and fills it again", async () => {
    // The Dawa laptop before STK-2, with Pumba in its list and a clock-in still waiting. Its cursor may be
    // past the stock's lines, which no laptop kept then: the upgrade leaves the note again, and the next sync
    // bootstraps, bringing every total. The cursor stays, so the PIN tiles still show meanwhile.
    const before = open(VERSIONS.slice(0, 5));
    await before.staff.put(ASHA);
    await before.product.put(PUMBA);
    await before.meta.bulkPut([
      { key: CURSOR, value: 120 },
      { key: LAST_DEVICE_SEQ, value: 58 },
    ]);
    await before.outbox.add({
      id: "0192f000-0000-7000-8000-0000000000d1",
      type: "clock",
      device_seq: 58,
      status: "waiting",
      attempts: 0,
      last_error: null,
    });
    before.close();

    const after = open(VERSIONS.slice(0, 6));
    await after.open();

    expect(after.verno).toBe(6);
    expect(await readCursor(after)).toBe(120);
    expect(await after.meta.get(REFILL_NEEDED)).toEqual({
      key: REFILL_NEEDED,
      value: 6,
    });
    expect(await needsBootstrap(after)).toBe(true);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await after.product.get(PUMBA.id)).toEqual(PUMBA);
    expect(await after.outbox.count()).toBe(1);
    expect((await after.meta.get(LAST_DEVICE_SEQ))?.value).toBe(58);
    expect(await after.stock_balance.count()).toBe(0);
  });

  it("moves a laptop at version 6 up to version 7 with everything kept, and nothing to fill again", async () => {
    // The Dawa laptop before SALE-4, with Pumba, its stock and a clock-in still waiting. Version 7 only adds a way to
    // search a drawer the laptop had, and brings no new list from the server: no note, no bootstrap.
    const before = open(VERSIONS.slice(0, 6));
    await before.staff.put(ASHA);
    await before.product.put(PUMBA);
    await before.stock_balance.put(PUMBA_STOCK);
    await before.meta.bulkPut([
      { key: CURSOR, value: 120 },
      { key: LAST_DEVICE_SEQ, value: 58 },
    ]);
    await before.outbox.add({
      id: "0192f000-0000-7000-8000-0000000000d1",
      type: "clock",
      device_seq: 58,
      status: "waiting",
      attempts: 0,
      last_error: null,
    });
    before.close();

    const after = open(VERSIONS.slice(0, 7));
    await after.open();

    expect(after.verno).toBe(7);
    expect(await readCursor(after)).toBe(120);
    expect(await needsBootstrap(after)).toBe(false);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await after.product.get(PUMBA.id)).toEqual(PUMBA);
    expect(await after.stock_balance.get(PUMBA_STOCK.id)).toEqual(PUMBA_STOCK);
    expect(await after.outbox.count()).toBe(1);
    expect((await after.meta.get(LAST_DEVICE_SEQ))?.value).toBe(58);
    expect(await after.pending_effects.count()).toBe(0);
  });

  it("moves a laptop at version 7 up to version 8 with its unsent work and cursor kept, and fills it again", async () => {
    // The Dawa laptop before CASH-1, with Pumba's stock and a clock-in still waiting. The side's other laptop may
    // have opened the drawer already, on a line this one passed over: the note again, and the next sync brings it.
    // The cursor stays, so the PIN tiles still show meanwhile.
    const before = open(VERSIONS.slice(0, 7));
    await before.staff.put(ASHA);
    await before.stock_balance.put(PUMBA_STOCK);
    await before.meta.bulkPut([
      { key: CURSOR, value: 120 },
      { key: LAST_DEVICE_SEQ, value: 58 },
    ]);
    await before.outbox.add({
      id: "0192f000-0000-7000-8000-0000000000d1",
      type: "clock",
      device_seq: 58,
      status: "waiting",
      attempts: 0,
      last_error: null,
    });
    before.close();

    const after = open(VERSIONS.slice(0, 8));
    await after.open();

    expect(after.verno).toBe(8);
    expect(await readCursor(after)).toBe(120);
    expect(await after.meta.get(REFILL_NEEDED)).toEqual({
      key: REFILL_NEEDED,
      value: 8,
    });
    expect(await needsBootstrap(after)).toBe(true);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
    expect(await after.stock_balance.get(PUMBA_STOCK.id)).toEqual(PUMBA_STOCK);
    expect(await after.outbox.count()).toBe(1);
    expect((await after.meta.get(LAST_DEVICE_SEQ))?.value).toBe(58);
    expect(await after.drawer_session.count()).toBe(0);
  });

  it("finds a drawer's day by the drawer and the date", async () => {
    // CASH-1: *Uza* asks "is Dawa's drawer open today?". Yesterday's day, never counted, is still on the laptop, and
    // is not the answer.
    const db = open(VERSIONS);
    const yesterday = {
      ...DAWA_OPENED,
      id: "019a5e00-0000-7000-8000-00000000020c",
      business_date: "2026-12-18",
    };
    await db.drawer_session.bulkPut([yesterday, DAWA_OPENED]);

    const today = await db.drawer_session
      .where("[account+business_date]")
      .equals([DAWA_OPENED.account, "2026-12-19"])
      .toArray();

    expect(today).toEqual([DAWA_OPENED]);
  });

  it("runs a later version's upgrade on a laptop at the version before, and keeps its rows", async () => {
    const before = open(VERSIONS);
    await before.staff.put(ASHA);
    before.close();

    const after = open([...VERSIONS, LATER]);
    await after.open();

    expect(after.verno).toBe(NEXT);
    expect(upgradesRun).toBe(1);
    expect(await after.table("debts").toArray()).toEqual([
      { id: ASHA.id, owes: "0" },
    ]);
    expect(await after.staff.get(ASHA.id)).toEqual(ASHA);
  });

  it("builds every version on a new laptop, with nothing to upgrade", async () => {
    const db = open([...VERSIONS, LATER]);
    await db.open();

    expect(db.verno).toBe(NEXT);
    expect(upgradesRun).toBe(0);
    expect(await db.table("debts").count()).toBe(0);
  });
});
