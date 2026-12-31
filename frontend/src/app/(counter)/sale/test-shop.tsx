// test-shop.tsx — the made-up shop the Uza screen's tests sell in (SALE-3), and the steps they take: the Dawa laptop,
// Asha logged in, Pumba with its bag and kilo, a Vyakula product, one with no price, and the shop's rounding step.
// Tests only. Fake data: every product, price and number here is made up.
import { fireEvent, screen } from "@testing-library/react";
import { vi } from "vitest";

import { saveDevice } from "@/features/devices/this-device";
import { arriveAtCounter } from "@/features/login/at-the-counter";
import { SELLING_KEYS } from "@/features/sales/may-sell";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import type {
  DrawerSessionRow,
  PriceRow,
  ProductRow,
  ProductSideRow,
  SellingUnitRow,
  SideRow,
} from "@/offline/db";
import { LAST_DEVICE_SEQ, LAST_RECEIPT_NUMBER } from "@/offline/sync/meta";
import { shopDatabase } from "@/offline/this-shop";
import { DAWA, DAWA_LAPTOP, VYAKULA } from "@/test/devices";
import { staffRow, theLaptopKnows } from "@/test/laptop";
import { render } from "@/test/render";
import {
  DAWA_DRAWER,
  DAWA_OPENED,
  DAWA_SIDE,
  KILO_1400,
  PUMBA,
  PUMBA_KILO,
  PUMBA_ON_DAWA,
  PUMBA_STOCK,
} from "@/test/shop-lists";

import CounterLayout from "../layout";
import SalePage from "./page";

/** Asha sells on Dawa: both keys there. */
export const ASHA = {
  ...staffRow("019a5e00-0000-7000-8000-0000000000c2", "Asha Mfano", "Asha"),
  permissions: {
    every_side: [],
    sides: [{ side: DAWA.id, permissions: [...SELLING_KEYS] }],
  },
};

export const VYAKULA_SIDE: SideRow = {
  ...DAWA_SIDE,
  id: VYAKULA.id,
  code: "F",
  name: "Vyakula",
  band: "striped",
};

/** Pumba's bag of 50 kg, beside its kilo, with the code printed on the bag. */
export const PUMBA_BAG: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000301",
  name: "Mfuko 50 kg",
  word_one: "mfuko",
  word_many: "mifuko",
  factor: "50.000",
  is_weighed: false,
  barcode: "6201234500012",
  is_default: false,
};
export const BAG_65000: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000302",
  selling_unit: PUMBA_BAG.id,
  retail: "65000.00",
};
/** Meneja raised the kilo to 1,450 from tomorrow: the laptop has the row today, and must not sell at it yet. */
export const KILO_1450_TOMORROW: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000303",
  retail: "1450.00",
  effective_from: "2026-12-22",
};

/** Sunflower cake, sold on Vyakula only. */
export const MASHUDU: ProductRow = {
  ...PUMBA,
  id: "019a5e00-0000-7000-8000-000000000311",
  name: "Mashudu ya alizeti",
  other_names: [],
};
export const MASHUDU_ON_VYAKULA: ProductSideRow = {
  ...PUMBA_ON_DAWA,
  id: "019a5e00-0000-7000-8000-000000000312",
  product: MASHUDU.id,
  side: VYAKULA.id,
};
export const MASHUDU_KILO: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000313",
  product: MASHUDU.id,
};
const MASHUDU_KILO_900: PriceRow = {
  ...KILO_1400,
  id: "019a5e00-0000-7000-8000-000000000314",
  selling_unit: MASHUDU_KILO.id,
  retail: "900.00",
};

/** Cattle salt on Dawa, whose kilo has no price yet. */
export const CHUMVI: ProductRow = {
  ...PUMBA,
  id: "019a5e00-0000-7000-8000-000000000321",
  name: "Chumvi ya mifugo",
  other_names: [],
};
const CHUMVI_ON_DAWA: ProductSideRow = {
  ...PUMBA_ON_DAWA,
  id: "019a5e00-0000-7000-8000-000000000322",
  product: CHUMVI.id,
};
export const CHUMVI_KILO: SellingUnitRow = {
  ...PUMBA_KILO,
  id: "019a5e00-0000-7000-8000-000000000323",
  product: CHUMVI.id,
};

/** 10:00 in Arusha, 21 December 2026, by the laptop's clock. */
export const MORNING = new Date("2026-12-21T07:00:00Z");

/** Dawa's drawer, opened at 07:12 that morning with 20,000. */
export const OPENED_TODAY: DrawerSessionRow = {
  ...DAWA_OPENED,
  business_date: "2026-12-21",
  opened_at: "2026-12-21T04:12:00Z",
};

export const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

/** Money as the screen writes it, its spaces plain, as Testing Library reads the page's. */
export const tsh = (amount: string) =>
  formatMoney(new Decimal(amount)).replace(/\s+/g, " ");

/** The shop's rounding step from 1 December, as a bootstrap and a pull leave it: its kind, and the shop's row. */
export async function roundingStep(step: string): Promise<void> {
  await db().setting_keys.put({
    key: "money.rounding_step",
    kind: "money",
    scope: "shop",
    default: "1.00",
  });
  await db().setting.put({
    id: "019a5e00-0000-7000-8000-000000000331",
    key: "money.rounding_step",
    side: null,
    value: step,
    effective_from: "2026-12-01",
  });
}

/** The Dawa laptop at 10:00 on 21 December, filled as a sync leaves it, with Asha on its staff. The clock alone is
 * pretend: the test database (fake-indexeddb) runs on setImmediate, which must stay real (SYNC-10). */
export async function fillTheLaptop(): Promise<void> {
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["Date"] });
  vi.setSystemTime(MORNING);
  saveDevice(DAWA_LAPTOP);
  await theLaptopKnows(ASHA);
  await db().side.bulkPut([DAWA_SIDE, VYAKULA_SIDE]);
  await db().product.bulkPut([PUMBA, MASHUDU, CHUMVI]);
  await db().product_side.bulkPut([
    PUMBA_ON_DAWA,
    MASHUDU_ON_VYAKULA,
    CHUMVI_ON_DAWA,
  ]);
  await db().selling_unit.bulkPut([
    PUMBA_KILO,
    PUMBA_BAG,
    MASHUDU_KILO,
    CHUMVI_KILO,
  ]);
  await db().price.bulkPut([
    KILO_1400,
    BAG_65000,
    KILO_1450_TOMORROW,
    MASHUDU_KILO_900,
  ]);
  // 1,335.5 kg of pumba on Dawa's shelf (E1's end).
  await db().stock_balance.put(PUMBA_STOCK);
  await roundingStep("1.00");
  // What a sale is saved with (SALE-4): Dawa's drawer, and where the laptop's two counts stand, as a bootstrap says.
  await db().payment_account.put(DAWA_DRAWER);
  // Opened this morning (CASH-1), as the sale waits for it: the tests of the waiting itself take it away.
  await db().drawer_session.put(OPENED_TODAY);
  await db().meta.bulkPut([
    { key: LAST_DEVICE_SEQ, value: 57 },
    { key: LAST_RECEIPT_NUMBER, value: 11 },
  ]);
}

/** The screen, inside the counter's frame, with Asha logged in at the home page; its search box. */
export async function theScreen(): Promise<HTMLElement> {
  arriveAtCounter(ASHA, 15, "server");
  render(
    <CounterLayout>
      <SalePage />
    </CounterLayout>,
  );
  return screen.findByRole("searchbox", { name: "Tafuta bidhaa" });
}

/** Types `text` into the search box, as Asha or a scanner does. */
export async function type(text: string): Promise<void> {
  const box = await screen.findByRole("searchbox", { name: "Tafuta bidhaa" });
  fireEvent.change(box, { target: { value: text } });
}

/** The found product named `name`, once the search has settled. */
export const product = (name: string) =>
  screen.findByRole("listitem", { name }, { timeout: 3000 });
