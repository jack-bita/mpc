// sale-stock-warning.test.tsx — the Uza screen warns when a sale takes more than this side's shelf holds, and lets the
// sale go on (SALE-3, ADR-0010); with the side's block on, the warning says so. Fake data: every number is made up.
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DAWA } from "@/test/devices";
import { BAG_SOLD, PUMBA_STOCK } from "@/test/shop-lists";

import { db, fillTheLaptop, product, theScreen, type } from "./test-shop";

beforeEach(fillTheLaptop);
afterEach(() => {
  vi.useRealTimers();
});

const BAG = "Pumba ya mahindi · Mfuko 50 kg";
const WARNING = "Kompyuta hii inaonyesha mzigo wa mifuko 26 + kilo 35.5 tu.";
const BLOCKED =
  "Kompyuta hii inaonyesha mzigo wa mifuko 26 + kilo 35.5 tu, na duka limezuia kuuza zaidi ya mzigo uliopo.";

/** A sale of `bags` bags of pumba, typed into the bag's line. */
async function bags(count: string) {
  await theScreen();
  await type("pum");
  const pumba = await product("Pumba ya mahindi");
  fireEvent.click(within(pumba).getByRole("button", { name: /^Mfuko 50 kg/ }));
  const box = await screen.findByRole("textbox", { name: `Idadi: ${BAG}` });
  fireEvent.change(box, { target: { value: count } });
}

/** Dawa blocks selling past its shelf from 1 December, as a pull leaves the rule. */
async function dawaBlocks() {
  await db().setting_keys.put({
    key: "stock.block_negative",
    kind: "yes_no",
    scope: "side",
    default: "false",
  });
  await db().setting.put({
    id: "019a5e00-0000-7000-8000-000000000341",
    key: "stock.block_negative",
    side: DAWA.id,
    value: "true",
    effective_from: "2026-12-01",
  });
}

describe("too little stock", () => {
  it("warns of 30 bags when the laptop holds mifuko 26 + kilo 35.5, and keeps the sale going", async () => {
    await bags("30");

    expect(await screen.findByText(WARNING)).toBeDefined();
    // Never a stop: the Jumla is worked out, and the cash can be typed.
    expect(
      screen.getByRole("textbox", { name: "Pesa aliyotoa" }),
    ).toBeDefined();
  });

  it("is quiet for what the shelf holds", async () => {
    // 30 first, until the warning shows: the stock is read by then, so the quiet below is the stock's answer, never a
    // look taken before it came.
    await bags("30");
    await screen.findByText(WARNING);

    fireEvent.change(screen.getByRole("textbox", { name: `Idadi: ${BAG}` }), {
      target: { value: "26" },
    });

    await waitFor(() => expect(screen.queryByText(WARNING)).toBeNull());
  });

  it("goes when a pull brings the lorry's bags", async () => {
    await bags("30");
    await screen.findByText(WARNING);

    // 10 more bags reach Dawa's shelf: 1,835.5 kg.
    await act(() =>
      db().stock_balance.put({ ...PUMBA_STOCK, quantity: "1835.500" }),
    );

    await waitFor(() => expect(screen.queryByText(WARNING)).toBeNull());
  });

  it("counts what was just sold here: with a bag gone, 26 is one too many, and the list says 25", async () => {
    // A sale of a bag kept on this laptop, which the server hasn't counted yet (SALE-4). Both reads see it at once: the
    // found product's stock and the warning's.
    await bags("26");
    const pumba = await product("Pumba ya mahindi");
    expect(
      within(pumba).getByText("Mzigo: mifuko 26 + kilo 35.5"),
    ).toBeDefined();
    expect(screen.queryByText(WARNING)).toBeNull();

    await act(() =>
      db().pending_effects.add({
        ...BAG_SOLD,
        id: "019a5e00-0000-7000-8000-000000000342",
        document_id: "019a5e00-0000-7000-8000-000000000343",
        posted_seq: null,
      }),
    );

    expect(
      await screen.findByText(
        "Kompyuta hii inaonyesha mzigo wa mifuko 25 + kilo 35.5 tu.",
      ),
    ).toBeDefined();
    expect(
      await screen.findByText("Mzigo: mifuko 25 + kilo 35.5"),
    ).toBeDefined();
  });

  it("says the shop blocks it where this side's rule is on", async () => {
    await dawaBlocks();
    await bags("30");

    expect(await screen.findByText(BLOCKED)).toBeDefined();
  });
});
