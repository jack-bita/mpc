// often.test.ts — how many of this laptop's sales each product was in, lately (SALE-16): what the sale's search puts
// first. The sales are saved as the Uza screen saves them, on a day of their own, in the test's pretend database.
// Fake data: every product and number here is made up.
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveDevice } from "@/features/devices/this-device";
import { DAWA_LAPTOP } from "@/test/devices";
import { ASHA, PUMBA } from "@/test/shop-lists";

import { readSoldOften, useSoldOften } from "./often";
import { saveDocument } from "./outbox";
import { SALE } from "./receipts";
import { LAST_DEVICE_SEQ } from "./sync/meta";
import { shopDatabase } from "./this-shop";

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

/** The shop's other laptop, whose sales a rescue file carried here. */
const VYAKULA_LAPTOP = "019a5e00-0000-7000-8000-0000000000e2";
const CHUMVI = "019a5e00-0000-7000-8000-000000000321";
/** 10:00 in Arusha, 21 December 2026. */
const NOW = Date.parse("2026-12-21T07:00:00Z");
const DAY = 24 * 60 * 60 * 1000;

/** A sale of `products`, one line each, made `daysAgo` days before now by the laptop's clock. */
async function sold(products: readonly string[], daysAgo = 0) {
  vi.setSystemTime(NOW - daysAgo * DAY);
  const saved = await saveDocument(db(), {
    type: SALE,
    schema_version: 1,
    created_by: ASHA.id,
    payload: { lines: products.map((product) => ({ product })) },
  });
  vi.setSystemTime(NOW);
  return saved;
}

beforeEach(async () => {
  // The clock alone is pretend: the test database runs on setImmediate, which must stay real (SYNC-10).
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["Date"] });
  vi.setSystemTime(NOW);
  saveDevice(DAWA_LAPTOP);
  await db().meta.put({ key: LAST_DEVICE_SEQ, value: 57 });
});
afterEach(() => {
  vi.useRealTimers();
});

describe("what this laptop sells often", () => {
  it("counts the sales each product was in", async () => {
    await sold([PUMBA.id]);
    await sold([PUMBA.id, CHUMVI]);
    await sold([PUMBA.id]);

    expect(await readSoldOften(db(), NOW)).toEqual(
      new Map([
        [PUMBA.id, 3],
        [CHUMVI, 1],
      ]),
    );
  });

  it("counts a sale once for a product, though two of its sizes are on it", async () => {
    // A bag and two kilos of pumba for one customer: asked for once.
    await sold([PUMBA.id, PUMBA.id]);

    expect(await readSoldOften(db(), NOW)).toEqual(new Map([[PUMBA.id, 1]]));
  });

  it("forgets a sale older than 30 days", async () => {
    await sold([CHUMVI], 31);
    await sold([PUMBA.id], 29);

    expect(await readSoldOften(db(), NOW)).toEqual(new Map([[PUMBA.id, 1]]));
  });

  it("leaves out a sale another laptop made, and every record that is no sale", async () => {
    const carried = await sold([CHUMVI]);
    await db().documents.update(carried.id, {
      carried_from: {
        device: VYAKULA_LAPTOP,
        device_seq: 9,
        loaded_by: ASHA.id,
      },
    });
    await saveDocument(db(), {
      type: "clock",
      schema_version: 1,
      created_by: ASHA.id,
      payload: { kind: "in", lines: [{ product: CHUMVI }] },
    });
    await sold([PUMBA.id]);

    expect(await readSoldOften(db(), NOW)).toEqual(new Map([[PUMBA.id, 1]]));
  });

  it("passes over a damaged sale, so the search never stops for one", async () => {
    for (const payload of [
      {},
      { lines: "none" },
      { lines: [null, 7, {}, { product: 7 }] },
    ])
      await saveDocument(db(), {
        type: SALE,
        schema_version: 1,
        created_by: ASHA.id,
        payload,
      });
    await sold([PUMBA.id]);

    expect(await readSoldOften(db(), NOW)).toEqual(new Map([[PUMBA.id, 1]]));
  });

  it("counts a sale just made, with no reload", async () => {
    const { result } = renderHook(() => useSoldOften());
    await waitFor(() => expect(result.current).toEqual(new Map()));

    await act(() => sold([PUMBA.id]));

    await waitFor(() =>
      expect(result.current).toEqual(new Map([[PUMBA.id, 1]])),
    );
  });
});
