// bootstrap.test.ts — a laptop's first full copy (SYNC-7, 03 §6.4): it fills every list and sets the
// cursor, all at once or not at all, and a refusal about the device is kept as the device check keeps it.
// It also keeps where the laptop's own count stands, so its next record carries on from it (SYNC-8).
import Dexie from "dexie";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiRefusal, NoConnection } from "@/api/refusal";
import {
  saveDevice,
  savedBlocked,
  savedDevice,
} from "@/features/devices/this-device";
import { APP_NUMBER } from "@/lib/version";
import { DAWA_LAPTOP } from "@/test/devices";
import { answer, refusal, sent } from "@/test/fake-server";
import {
  ASHA,
  BAG_SOLD,
  BOOTSTRAP,
  DAWA_OPENED,
  DAWA_SIDE,
  PUMBA,
} from "@/test/shop-lists";

import { openShopDatabase, type ShopDatabase } from "../db";
import { bootstrap, needsBootstrap, WrongShop } from "./bootstrap";
import { AppTooOld } from "./pull";
import {
  CURSOR,
  LAST_DEVICE_SEQ,
  LAST_RECEIPT_NUMBER,
  readCursor,
  readLastDeviceSeq,
  readLastReceiptNumber,
  REFILL_NEEDED,
} from "./meta";

vi.mock("@/api/client", async (importOriginal) =>
  (await import("@/test/fake-server")).withFakeServer(await importOriginal()),
);

const BOOTSTRAP_ROUTE = "/api/sync/v1/bootstrap/";

// Each test opens the Dawa laptop's database fresh, and deletes it after: a laptop that never synced.
let db: ShopDatabase;
function freshDatabase(): ShopDatabase {
  db = openShopDatabase(DAWA_LAPTOP.shop.id);
  return db;
}
afterEach(async () => {
  db.close();
  await Dexie.delete(db.name);
  vi.restoreAllMocks();
});

describe("the bootstrap", () => {
  it("writes nothing when this app is below the lowest the server serves", async () => {
    // An old tab's sync reaches the bootstrap before its update: filled by the old code, the database would
    // get no drawer for a list a newer release added, and a cursor past that list's lines for good.
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, {
      status: 200,
      body: { ...BOOTSTRAP, min_app_version: APP_NUMBER + 1 },
    });

    await expect(bootstrap(db)).rejects.toBeInstanceOf(AppTooOld);

    expect(await db.staff.count()).toBe(0);
    expect(await readCursor(db)).toBeNull();
  });

  it("writes nothing from a copy of another shop", async () => {
    // The Dawa laptop believes it belongs to MPC, but was paired to another shop since: the server's copy
    // is that shop's. Filled into MPC's database, the counter would show the other shop's staff.
    freshDatabase();
    const otherShop = "019a5e00-0000-7000-8000-0000000000b1";
    answer("GET", BOOTSTRAP_ROUTE, {
      status: 200,
      body: { ...BOOTSTRAP, shop: otherShop },
    });

    await expect(bootstrap(db)).rejects.toBeInstanceOf(WrongShop);

    expect(await db.staff.count()).toBe(0);
    expect(await db.side.count()).toBe(0);
    expect(await readCursor(db)).toBeNull();
    // Still unfilled: once the device check names the new shop, its own database fills.
    expect(await needsBootstrap(db)).toBe(true);
  });

  it("fills a fresh laptop with every list, and sets the cursor", async () => {
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });
    expect(await needsBootstrap(db)).toBe(true);

    await bootstrap(db);

    expect(await db.side.toArray()).toEqual(BOOTSTRAP.side);
    expect(await db.payment_account.toArray()).toEqual(
      BOOTSTRAP.payment_account,
    );
    expect(await db.staff.toArray()).toEqual(BOOTSTRAP.staff);
    expect(await db.setting.toArray()).toEqual(BOOTSTRAP.setting);
    expect(await db.setting_keys.toArray()).toEqual(BOOTSTRAP.setting_keys);
    // The product list (CAT-6): Pumba, its tag, its side, its kilo and the kilo's price.
    expect(await db.tag.toArray()).toEqual(BOOTSTRAP.tag);
    expect(await db.product.toArray()).toEqual(BOOTSTRAP.product);
    expect(await db.product_side.toArray()).toEqual(BOOTSTRAP.product_side);
    expect(await db.product_tag.toArray()).toEqual(BOOTSTRAP.product_tag);
    expect(await db.selling_unit.toArray()).toEqual(BOOTSTRAP.selling_unit);
    expect(await db.price.toArray()).toEqual(BOOTSTRAP.price);
    // The stock (STK-2): a lot, and Pumba's total on Dawa's shelf.
    expect(await db.batch.toArray()).toEqual(BOOTSTRAP.batch);
    expect(await db.stock_balance.toArray()).toEqual(BOOTSTRAP.stock_balance);
    // The open drawers (CASH-1): Dawa's, opened by Asha this morning on another laptop.
    expect(await db.drawer_session.toArray()).toEqual(BOOTSTRAP.drawer_session);
    expect(await readCursor(db)).toBe(120);
    // Filled now: the next sync pulls instead.
    expect(await needsBootstrap(db)).toBe(false);
  });

  it("takes a shop with no changes yet, at cursor 0", async () => {
    // A shop just set up has written no change: the server answers 0, a real cursor, not "none".
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, {
      status: 200,
      body: { ...BOOTSTRAP, cursor: 0 },
    });

    await bootstrap(db);

    expect(await readCursor(db)).toBe(0);
    expect(await needsBootstrap(db)).toBe(false);
  });

  it("keeps the laptop's last number, so its next record carries on from it", async () => {
    // The server says this laptop's last record was #57: its next one is #58, never #1 (SYNC-8).
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await readLastDeviceSeq(db)).toBe(57);
  });

  it("keeps its own number when filled again, if it is ahead of the server's", async () => {
    // Filled again (SYNC-13) while #58 to #70 still wait in its outbox: the server has seen only #57,
    // and counting from it would give #58 a second time.
    freshDatabase();
    await db.meta.put({ key: LAST_DEVICE_SEQ, value: 70 });
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await readLastDeviceSeq(db)).toBe(70);
  });

  it("brings the laptop's last receipt back, so its next sale goes on from it", async () => {
    // The server knows V1-0011: wiped and filled again, the laptop's next receipt is 0012, never 0001 (SALE-4).
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await readLastReceiptNumber(db)).toBe(11);
  });

  it("keeps its own last receipt when filled again, if it is ahead of the server's", async () => {
    // Three sales wait in its outbox (0012 to 0014): the server's 11 would hand 0012 to a second customer.
    freshDatabase();
    await db.meta.put({ key: LAST_RECEIPT_NUMBER, value: 14 });
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await readLastReceiptNumber(db)).toBe(14);
  });

  it.each([
    ["the laptop's own count stands", 14, 14],
    ["a wiped laptop starts from 0, never from no number at all", null, 0],
    ["and a count already spoiled is put right", NaN, 0],
  ])("reads a server that sends no receipt count: %s", async (_, own, kept) => {
    // The server put back to the release before SALE-4, while the laptop kept its newer app.
    freshDatabase();
    if (own !== null)
      await db.meta.put({ key: LAST_RECEIPT_NUMBER, value: own });
    // Undefined leaves the field out of the JSON, as the older server's answer has none.
    answer("GET", BOOTSTRAP_ROUTE, {
      status: 200,
      body: { ...BOOTSTRAP, last_receipt_number: undefined },
    });

    await bootstrap(db);

    expect(await readLastReceiptNumber(db)).toBe(kept);
    expect((await db.meta.get(LAST_RECEIPT_NUMBER))?.value).toBe(kept);
  });

  it("is needed again by a laptop filled before its number was kept", async () => {
    // Filled by SYNC-7, before the bootstrap named the laptop's last number: it has a cursor but no
    // number, so it could never save. It fills itself again, once, and learns where its count stands.
    freshDatabase();
    await db.meta.put({ key: CURSOR, value: 110 });
    expect(await needsBootstrap(db)).toBe(true);
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await readLastDeviceSeq(db)).toBe(57);
    expect(await needsBootstrap(db)).toBe(false);
  });

  it("drops the pending effects its cursor has passed when filled again, and keeps the rest", async () => {
    // Filled again at change 120. A sale posted at 119 is in the totals it brings, and would be counted twice; one
    // posted at 121, or not sent yet, is in none of them, and its bag must stay off the shelf (SALE-4).
    freshDatabase();
    await db.pending_effects.bulkPut([
      { ...BAG_SOLD, id: "counted", document_id: "d1", posted_seq: 119 },
      { ...BAG_SOLD, id: "at-cursor", document_id: "d2", posted_seq: 120 },
      { ...BAG_SOLD, id: "later", document_id: "d3", posted_seq: 121 },
      { ...BAG_SOLD, id: "unsent", document_id: "d4", posted_seq: null },
    ]);
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(
      (await db.pending_effects.toArray()).map((row) => row.id).sort(),
    ).toEqual(["later", "unsent"]);
  });

  it("keeps no record the server no longer sends, when filled again", async () => {
    freshDatabase();
    const left = { ...ASHA, id: "019a5e00-0000-7000-8000-0000000000c9" };
    await db.staff.put(left);
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await db.staff.toArray()).toEqual([ASHA]);
  });

  it("is needed again while a database version asks for a refill, and takes the note away", async () => {
    // A laptop moved up to version 5 (CAT-6): a cursor and a number, and the note. The next sync fills it
    // again, and the note goes with the same transaction, so the sync after pulls.
    freshDatabase();
    await db.meta.bulkPut([
      { key: CURSOR, value: 90 },
      { key: LAST_DEVICE_SEQ, value: 57 },
      { key: REFILL_NEEDED, value: 5 },
    ]);
    expect(await needsBootstrap(db)).toBe(true);
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await db.meta.get(REFILL_NEEDED)).toBeUndefined();
    expect(await readCursor(db)).toBe(120);
    expect(await needsBootstrap(db)).toBe(false);
  });

  it("keeps no product the server no longer sends, when filled again", async () => {
    // Filled again after version 5's upgrade (CAT-6): a product archived since, still on the laptop, goes.
    freshDatabase();
    const archived = { ...PUMBA, id: "019a5e00-0000-7000-8000-0000000002f1" };
    await db.product.put(archived);
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await db.product.toArray()).toEqual([PUMBA]);
  });

  it("keeps no open drawer the server no longer sends, when filled again", async () => {
    // Counted since on another laptop (CASH-3): no longer open, so it goes from this one.
    freshDatabase();
    const counted = {
      ...DAWA_OPENED,
      id: "019a5e00-0000-7000-8000-0000000002f2",
      business_date: "2026-12-18",
    };
    await db.drawer_session.put(counted);
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(await db.drawer_session.toArray()).toEqual([DAWA_OPENED]);
  });

  it("saves nothing when it fails halfway", async () => {
    // As a tab closed while the copy is being written: the staff list fails after the sides were
    // written, so the transaction is undone, sides too, and no cursor says the copy is whole.
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });
    vi.spyOn(db.staff, "bulkPut").mockRejectedValue(new Error("tab closed"));

    await expect(bootstrap(db)).rejects.toThrow("tab closed");

    expect(await db.side.count()).toBe(0);
    expect(await db.meta.get(CURSOR)).toBeUndefined();
    expect(await readLastDeviceSeq(db)).toBeNull();
    expect(await needsBootstrap(db)).toBe(true);
  });

  it("locks the app when the laptop is blocked, and saves nothing", async () => {
    freshDatabase();
    saveDevice(DAWA_LAPTOP);
    answer("GET", BOOTSTRAP_ROUTE, refusal(401, "device.blocked"));

    await expect(bootstrap(db)).rejects.toBeInstanceOf(ApiRefusal);

    expect(savedBlocked()).toBe(true);
    // The device stays known, so the lock can name it.
    expect(savedDevice()).toEqual(DAWA_LAPTOP);
    expect(await needsBootstrap(db)).toBe(true);
  });

  it("forgets the device when its key opens none", async () => {
    freshDatabase();
    saveDevice(DAWA_LAPTOP);
    answer("GET", BOOTSTRAP_ROUTE, refusal(401, "not_authenticated"));

    await expect(bootstrap(db)).rejects.toBeInstanceOf(ApiRefusal);

    expect(savedDevice()).toBeNull();
    expect(savedBlocked()).toBe(false);
  });

  it("keeps the device as it was when the network is down", async () => {
    freshDatabase();
    saveDevice(DAWA_LAPTOP);
    answer("GET", BOOTSTRAP_ROUTE, () => {
      throw new TypeError("Failed to fetch");
    });

    await expect(bootstrap(db)).rejects.toBeInstanceOf(NoConnection);

    expect(savedDevice()).toEqual(DAWA_LAPTOP);
    expect(savedBlocked()).toBe(false);
    expect(await needsBootstrap(db)).toBe(true);
  });

  it("asks the bootstrap route once", async () => {
    freshDatabase();
    answer("GET", BOOTSTRAP_ROUTE, { status: 200, body: BOOTSTRAP });

    await bootstrap(db);

    expect(sent.map((request) => new URL(request.url).pathname)).toEqual([
      BOOTSTRAP_ROUTE,
    ]);
    expect(await db.side.get(DAWA_SIDE.id)).toEqual(DAWA_SIDE);
  });
});
