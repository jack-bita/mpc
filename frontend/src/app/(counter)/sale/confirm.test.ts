// confirm.test.ts — a sale's lines as the document the server keeps (SALE-4): its shape and its numbers as text, the
// stock it takes, the drawer its cash goes into, and each reason that holds *Thibitisha*. Fake data: every price is
// made up.
import { describe, expect, it } from "vitest";

import { Decimal } from "@/lib/decimal";
import type {
  PaymentAccountRow,
  PriceRow,
  ProductRow,
  SellingUnitRow,
} from "@/offline/db";
import { DAWA, VYAKULA } from "@/test/devices";
import {
  ASHA,
  DAWA_DRAWER,
  KILO_1400,
  PUMBA,
  PUMBA_KILO,
} from "@/test/shop-lists";

import { type Checked, drawerOf, saleDocument, whyHeld } from "./confirm";
import type { SaleLine } from "./lines";
import type { LineStock } from "./stock-warning";

const PUMBA_BAG: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000301",
  name: "Mfuko 50 kg",
  factor: "50.000",
};
/** The bag may be bargained down to 60,000; the kilo not at all (KILO_1400 has no floor). */
const BAG_65000: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000302",
  selling_unit: PUMBA_BAG.id,
  retail: "65000.00",
  floor: "60000.00",
};
const DIP: ProductRow = {
  ...PUMBA,
  id: "019a5e00-0000-7000-8000-000000000401",
  name: "Dawa ya kupe",
  tracks_batches: true,
};
const STEP = new Decimal("1");

const BAG_LINE: SaleLine = {
  id: "019a5e00-0000-7000-8000-000000000411",
  product: PUMBA,
  unit: PUMBA_BAG,
  price: BAG_65000,
  quantity: "1",
};
const KILO_LINE: SaleLine = {
  id: "019a5e00-0000-7000-8000-000000000412",
  product: PUMBA,
  unit: PUMBA_KILO,
  price: KILO_1400,
  quantity: "2",
};
const LINES = [BAG_LINE, KILO_LINE];

/** The sale of LINES, as Asha confirms it on Dawa's laptop. */
const made = (step = STEP) =>
  saleDocument({
    lines: LINES,
    step,
    drawer: DAWA_DRAWER.id,
    seller: ASHA.id,
    side: DAWA.id,
  });

/** Every value in `value`, however deep. */
function everyValue(value: unknown): unknown[] {
  return typeof value === "object" && value !== null
    ? Object.values(value).flatMap(everyValue)
    : [value];
}

describe("the document", () => {
  it("is the sale the server reads: a bag and two kilos, 67,800", () => {
    const { draft } = made();
    const payload = draft.payload as { cash: { payment_id: string } };

    // The very boxes of SaleShape (backend/apps/sales/documents.py), but `number`, which the save gives.
    expect(draft).toEqual({
      type: "sale",
      schema_version: 1,
      created_by: ASHA.id,
      payload: {
        rounding_step: "1.00",
        total: "67800.00",
        lines: [
          {
            id: BAG_LINE.id,
            product: PUMBA.id,
            selling_unit: PUMBA_BAG.id,
            quantity: "1.000",
            list_price: "65000.00",
            floor_price: "60000.00",
            unit_price: "65000.00",
            line_total: "65000.00",
            batch: null,
          },
          {
            id: KILO_LINE.id,
            product: PUMBA.id,
            selling_unit: PUMBA_KILO.id,
            quantity: "2.000",
            list_price: "1400.00",
            floor_price: null,
            unit_price: "1400.00",
            line_total: "2800.00",
            batch: null,
          },
        ],
        cash: {
          payment_id: payload.cash.payment_id,
          account: DAWA_DRAWER.id,
          amount: "67800.00",
        },
      },
    });
    expect(payload.cash.payment_id).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("carries every amount as text, never a number (rule 3)", () => {
    const { draft, effects } = made();

    for (const value of everyValue([draft.payload, effects]))
      expect(value === null || typeof value === "string").toBe(true);
  });

  it("rounds each line by the shop's step, and the lines still add up to the total and the cash", () => {
    // At a step of 500: 65,000 stays, and 2 × 1,400 = 2,800 becomes 3,000.
    const payload = made(new Decimal("500")).draft.payload;

    expect(payload).toMatchObject({
      rounding_step: "500.00",
      total: "68000.00",
      lines: [{ line_total: "65000.00" }, { line_total: "3000.00" }],
      cash: { amount: "68000.00" },
    });
  });

  it("gives each sale a payment of its own", () => {
    const paymentOf = (sale: ReturnType<typeof made>) =>
      (sale.draft.payload as { cash: { payment_id: string } }).cash.payment_id;

    expect(paymentOf(made())).not.toBe(paymentOf(made()));
  });

  it("takes each line's goods off this side's shelf, in the base unit", () => {
    expect(made().effects).toEqual([
      { product: PUMBA.id, side: DAWA.id, quantity: "-50.000" },
      { product: PUMBA.id, side: DAWA.id, quantity: "-2.000" },
    ]);
  });

  it("is never made from a line whose quantity isn't a number: Thibitisha is held then", () => {
    expect(() =>
      saleDocument({
        lines: [{ ...KILO_LINE, quantity: "" }],
        step: STEP,
        drawer: DAWA_DRAWER.id,
        seller: ASHA.id,
        side: DAWA.id,
      }),
    ).toThrow(RangeError);
  });
});

describe("the drawer", () => {
  const MPESA: PaymentAccountRow = {
    ...DAWA_DRAWER,
    id: "019a5e00-0000-7000-8000-000000000421",
    kind: "mobile_money",
  };
  const VYAKULA_DRAWER: PaymentAccountRow = {
    ...DAWA_DRAWER,
    id: "019a5e00-0000-7000-8000-000000000422",
    sides: [VYAKULA.id],
  };

  it("is this side's cash drawer, never its mobile money or the other side's drawer", () => {
    expect(drawerOf([MPESA, VYAKULA_DRAWER, DAWA_DRAWER], DAWA.id)).toBe(
      DAWA_DRAWER.id,
    );
  });

  it("is none where the side has no drawer", () => {
    expect(drawerOf([MPESA, VYAKULA_DRAWER], DAWA.id)).toBeNull();
  });
});

describe("what holds Thibitisha", () => {
  const stockOfPumba = (stock: string) =>
    new Map<string, LineStock>([
      [
        PUMBA.id,
        { stock: new Decimal(stock), units: [PUMBA_BAG], tracksBatches: false },
      ],
    ]);
  const ready: Checked = {
    lines: LINES,
    total: new Decimal("67800"),
    given: "70,000",
    stocks: stockOfPumba("1335.5"),
    blocked: false,
    drawer: DAWA_DRAWER.id,
  };

  it("is nothing for a sale that is ready, and for an empty cash box: the exact amount was paid", () => {
    expect(whyHeld(ready)).toBeUndefined();
    expect(whyHeld({ ...ready, given: "" })).toBeUndefined();
    expect(whyHeld({ ...ready, given: "67800" })).toBeUndefined();
  });

  it("is the total, while a line has no number, on an empty sale, and when there is nothing to pay", () => {
    expect(whyHeld({ ...ready, total: undefined })).toEqual({
      kind: "noTotal",
    });
    // An empty sale adds up to 0, and the server keeps no sale of nothing (sale.no_lines, sale.total_zero).
    const nothing = new Decimal("0");
    expect(whyHeld({ ...ready, lines: [], total: nothing })).toEqual({
      kind: "noTotal",
    });
    expect(whyHeld({ ...ready, total: nothing })).toEqual({ kind: "noTotal" });
  });

  it("is a medicine with lots, named, until SALE-8 lets the seller pick the lot", () => {
    const dip: SaleLine = {
      ...KILO_LINE,
      id: "019a5e00-0000-7000-8000-000000000413",
      product: DIP,
    };

    expect(whyHeld({ ...ready, lines: [BAG_LINE, dip] })).toEqual({
      kind: "lots",
      product: "Dawa ya kupe",
    });
  });

  it("is more than the shelf holds, named, only where the side blocks it (ADR-0010)", () => {
    // 52 kg asked, 51.9 on the shelf.
    const short = { ...ready, stocks: stockOfPumba("51.9") };

    expect(whyHeld(short)).toBeUndefined();
    expect(whyHeld({ ...short, blocked: true })).toEqual({
      kind: "overStock",
      product: PUMBA.name,
    });
    expect(whyHeld({ ...ready, blocked: true })).toBeUndefined();
  });

  it("is a drawer missing on this laptop", () => {
    expect(whyHeld({ ...ready, drawer: null })).toEqual({ kind: "noDrawer" });
  });

  it("is cash that falls short, or isn't a number", () => {
    expect(whyHeld({ ...ready, given: "67799" })).toEqual({
      kind: "cashShort",
    });
    expect(whyHeld({ ...ready, given: "elfu" })).toEqual({
      kind: "cashInvalid",
    });
  });

  it("is cash far past the total: a code scanned into the box, or a zero too many", () => {
    // Codes of 8 and 12 digits, as a scanner types them where the keyboard is (SALE-4's review).
    for (const given of ["62012345", "620123450001", "167800"])
      expect(whyHeld({ ...ready, given }), given).toEqual({
        kind: "cashTooMuch",
      });
    // 99,999 of change is odd, and still the seller's to say.
    expect(whyHeld({ ...ready, given: "167799" })).toBeUndefined();
  });

  it("waits, with nothing to say, while the laptop's own rows are read", () => {
    expect(whyHeld({ ...ready, drawer: undefined })).toEqual({
      kind: "reading",
    });
    // The stock matters only where the side blocks: elsewhere a slow read never keeps a customer waiting.
    expect(whyHeld({ ...ready, stocks: undefined, blocked: true })).toEqual({
      kind: "reading",
    });
    expect(whyHeld({ ...ready, stocks: undefined })).toBeUndefined();
    // The last sale's stocks, for a moment after a new product is added: this one's isn't among them yet.
    expect(whyHeld({ ...ready, stocks: new Map(), blocked: true })).toEqual({
      kind: "reading",
    });
  });

  it("is a product gone from the laptop, named, where the side blocks: it has no count to sell by", () => {
    // Archived by a pull while its line was on the sale (SALE-4's review).
    const gone = { ...ready, stocks: new Map([[PUMBA.id, null]]) };

    expect(whyHeld({ ...gone, blocked: true })).toEqual({
      kind: "gone",
      product: PUMBA.name,
    });
    // Elsewhere it is sold: the server keeps the sale, and flags it for the manager (not_for_sale, SALE-15).
    expect(whyHeld(gone)).toBeUndefined();
  });
});
