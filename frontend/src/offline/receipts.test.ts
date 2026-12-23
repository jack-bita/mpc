// receipts.test.ts — a receipt's number, made on the laptop with its sale (SALE-4, ADR-0007): V1-0012 is side V,
// laptop 1, its 12th sale. Taken in the sale's own save, so a number and its sale land together or not at all.
import Dexie from "dexie";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DAWA_LAPTOP } from "@/test/devices";
import { ASHA, BAG_SOLD } from "@/test/shop-lists";

import { openShopDatabase, type ShopDatabase } from "./db";
import { type Draft, saveDocument, saveWithReceipt } from "./outbox";
import { receiptCount, receiptNumber } from "./receipts";
import {
  LAST_DEVICE_SEQ,
  LAST_RECEIPT_NUMBER,
  readLastDeviceSeq,
  readLastReceiptNumber,
} from "./sync/meta";

let db: ShopDatabase;

/** The Vyakula laptop, filled, its last receipt `last`; none yet when it is left out. */
async function filledLaptop(last?: number): Promise<void> {
  db = openShopDatabase(DAWA_LAPTOP.shop.id);
  await db.meta.put({ key: LAST_DEVICE_SEQ, value: 57 });
  if (last !== undefined)
    await db.meta.put({ key: LAST_RECEIPT_NUMBER, value: last });
}

/** The laptop as its receipts name it: side V, number 1. */
const V1 = { side: "V", laptop: 1 };

/** A sale as its screen hands it over, all but its number. What a sale holds is confirm.ts's; here, only a mark. */
const SALE: Draft = {
  type: "sale",
  schema_version: 1,
  created_by: ASHA.id,
  payload: { total: "65000" },
};

const CLOCK_IN: Draft = {
  type: "clock",
  schema_version: 1,
  created_by: ASHA.id,
  payload: { kind: "in", last_server_time: "2026-12-22T04:58:00Z" },
};

describe("a receipt's number", () => {
  it.each([
    [1, "V1-0001"],
    [12, "V1-0012"],
    [9999, "V1-9999"],
    // Past 9999 it grows: never back to 0000, which a customer may still hold.
    [10000, "V1-10000"],
  ])("of sale %i is %s", (count, number) => {
    expect(receiptNumber(V1, count)).toBe(number);
  });
});

describe("the count read back from a receipt's number", () => {
  it.each([
    ["V1-0012", 1, 12],
    ["V1-10000", 1, 10000],
    ["D12-0040", 12, 40],
    ["D1-999999999", 1, 999999999],
  ])("%s was laptop %i's sale %i", (number, laptop, count) => {
    expect(receiptCount(number, laptop)).toBe(count);
  });

  // Laptop 1's twelfth sale says nothing of laptop 2's or 12's, whose own counts start by themselves.
  it.each([2, 12, 11])("D1-0012 says nothing of laptop %i", (laptop) => {
    expect(receiptCount("D1-0012", laptop)).toBeUndefined();
  });

  // Longer than the server reads too (last_receipt_number): taken as the count, every later receipt would be that long.
  it.each(["D1-1000000000", "D1-", "D1-00x2", "0012", "", undefined, 12])(
    "%s says nothing",
    (number) => {
      expect(receiptCount(number, 1)).toBeUndefined();
    },
  );
});

describe("saving a sale with its receipt", () => {
  afterEach(async () => {
    vi.restoreAllMocks();
    db.close();
    await Dexie.delete(db.name);
  });

  it("gives it the next number, in what it sends to the server", async () => {
    await filledLaptop(11);

    const saved = await saveWithReceipt(db, SALE, V1, [BAG_SOLD]);

    expect(saved.number).toBe("V1-0012");
    // Beside what the screen gave: the server reads the number from the sale's payload (SALE-15).
    expect((await db.documents.get(saved.id))?.payload).toEqual({
      number: "V1-0012",
      total: "65000",
    });
    expect(await readLastReceiptNumber(db)).toBe(12);
    // And all a save does: its place in the line, and its stock change.
    expect((await db.outbox.get(saved.id))?.device_seq).toBe(58);
    expect(await db.pending_effects.count()).toBe(1);
  });

  it("starts at 0001 on a laptop that never sold", async () => {
    // Filled before SALE-4, it has no such note at all: no laptop could sell then, so none is the same as 0.
    await filledLaptop();

    expect((await saveWithReceipt(db, SALE, V1)).number).toBe("V1-0001");
  });

  it("takes no number when the save fails, so the next sale gets it", async () => {
    // The battery dies halfway, or the disk is full: the number goes back with the rest (lesson 1).
    await filledLaptop(11);
    vi.spyOn(db.pending_effects, "bulkAdd").mockRejectedValueOnce(
      new Error("disk full"),
    );

    await expect(saveWithReceipt(db, SALE, V1, [BAG_SOLD])).rejects.toThrow(
      "disk full",
    );

    expect(await readLastReceiptNumber(db)).toBe(11);
    expect(await readLastDeviceSeq(db)).toBe(57);
    expect(await db.documents.count()).toBe(0);
    const again = await saveWithReceipt(db, SALE, V1, [BAG_SOLD]);
    expect(again.number).toBe("V1-0012");
  });

  it("gives two sales saved at once two numbers, from two tabs too", async () => {
    await filledLaptop(11);
    const otherTab = openShopDatabase(DAWA_LAPTOP.shop.id);

    const both = await Promise.all([
      saveWithReceipt(db, SALE, V1),
      saveWithReceipt(otherTab, SALE, V1),
    ]);
    otherTab.close();

    expect(both.map((saved) => saved.number).sort()).toEqual([
      "V1-0012",
      "V1-0013",
    ]);
  });

  it("is not counted by a clock-in between two sales", async () => {
    // Every record takes the laptop's next number (#58, #59, #60), whatever its kind; a receipt is a sale's alone.
    await filledLaptop(11);

    const first = await saveWithReceipt(db, SALE, V1);
    const clock = await saveDocument(db, CLOCK_IN);
    const second = await saveWithReceipt(db, SALE, V1);

    expect([first.device_seq, clock.device_seq, second.device_seq]).toEqual([
      58, 59, 60,
    ]);
    expect([first.number, second.number]).toEqual(["V1-0012", "V1-0013"]);
    expect(clock.payload).toEqual(CLOCK_IN.payload);
  });
});
