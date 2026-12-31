// shop-lists.ts — a made-up shop's lists as the sync routes send them: the bootstrap's answer, and
// records for pull pages (SYNC-7). Tests only. Fake data: every id, name and number here is made up.
import type { components } from "@/api/schema";

import type { EffectDraft } from "@/offline/outbox";

import { DAWA, DAWA_LAPTOP } from "./devices";

type Schemas = components["schemas"];

export const DAWA_SIDE: Schemas["SideRecord"] = {
  id: DAWA.id,
  code: "D",
  name: "Dawa",
  sale_flow: "one_screen",
  is_live: true,
  band: "blue",
};

export const DAWA_DRAWER: Schemas["PaymentAccountRecord"] = {
  id: "019a5e00-0000-7000-8000-0000000000e1",
  kind: "cash_drawer",
  name: "Droo ya Dawa",
  provider: "",
  number: "",
  sides: [DAWA.id],
};

export const ASHA: Schemas["StaffRecord"] = {
  id: "019a5e00-0000-7000-8000-0000000000c2",
  full_name: "Asha Mfano",
  display_name: "Asha",
  photo: null,
  status: "active",
  pin_changed_at: null,
  language: "sw",
  font: "default",
  permissions: { every_side: [], sides: [] },
};

/** The shop's idle lock: 15 minutes from 1 November, for the whole shop. */
export const IDLE_15: Schemas["SettingRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000101",
  key: "session.idle_minutes",
  side: null,
  value: "15",
  effective_from: "2026-11-01",
};

export const IDLE_RULE: Schemas["SettingKeyRecord"] = {
  key: "session.idle_minutes",
  kind: "whole",
  scope: "shop",
  default: "10",
};

/** The product list (CAT-6): Pumba, tagged Chakula, sold on Dawa by the kilo at 1,400. */
export const CHAKULA: Schemas["TagRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000201",
  group: "use",
  name: "Chakula cha ng'ombe",
  synonyms: ["lishe"],
};

export const PUMBA: Schemas["ProductRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000202",
  name: "Pumba ya mahindi",
  other_names: ["pumba"],
  base_unit: "kg",
  barcodes: [],
  tracks_batches: false,
  prescription_only: false,
  photo: null,
};

export const PUMBA_ON_DAWA: Schemas["ProductSideRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000203",
  product: PUMBA.id,
  side: DAWA.id,
  shelf_label: "A3",
};

export const PUMBA_TAGGED: Schemas["ProductTagRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000204",
  product: PUMBA.id,
  tag: CHAKULA.id,
};

export const PUMBA_KILO: Schemas["SellingUnitRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000205",
  product: PUMBA.id,
  name: "Kilo",
  word_one: "kilo",
  word_many: "kilo",
  factor: "1.000",
  is_weighed: true,
  barcode: "",
  is_default: true,
};

/** A kilo of Pumba at 1,400 from 1 December. */
export const KILO_1400: Schemas["PriceRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000206",
  selling_unit: PUMBA_KILO.id,
  retail: "1400.00",
  jumla: null,
  floor: null,
  effective_from: "2026-12-01",
};

/** Pumba on Dawa's shelf: 1,335.5 kg, E1's end (STK-1), which the counter writes "mifuko 26 + kilo 35.5". */
export const PUMBA_STOCK: Schemas["StockBalanceRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000207",
  side: DAWA.id,
  location: "019a5e00-0000-7000-8000-000000000208",
  product: PUMBA.id,
  batch: null,
  quantity: "1335.500",
};

/** A bag of pumba sold on Dawa: the change its sale makes to the stock, as the screen hands it to saveDocument
 * (SALE-4): 50 kg less, in the base unit. */
export const BAG_SOLD: EffectDraft = {
  product: PUMBA.id,
  side: DAWA.id,
  quantity: "-50.000",
};

/** Lot LT-1 of a tick dip, expiring 30 June 2027 (STK-2). The dip itself isn't in BOOTSTRAP's list of
 * products, so a test that needs it on sale puts it on the laptop first (stock.test.ts). */
export const DIP_LOT: Schemas["BatchRecord"] = {
  id: "019a5e00-0000-7000-8000-000000000209",
  product: "019a5e00-0000-7000-8000-00000000020a",
  lot_number: "LT-1",
  expiry_date: "2027-06-30",
};

/** Dawa's drawer, opened by Asha at 07:12 on 19 December with 20,000 (CASH-1). */
export const DAWA_OPENED: Schemas["DrawerSessionRecord"] = {
  id: "019a5e00-0000-7000-8000-00000000020b",
  account: DAWA_DRAWER.id,
  business_date: "2026-12-19",
  opening_cash: "20000.00",
  opened_by: ASHA.id,
  opened_at: "2026-12-19T04:12:00Z",
};

/** What GET /api/sync/v1/bootstrap/ answers for that shop, the Dawa laptop's, valid at change 120, to a
 * laptop whose last record was #57. */
export const BOOTSTRAP: Schemas["BootstrapAnswer"] = {
  shop: DAWA_LAPTOP.shop.id,
  min_app_version: 1,
  cursor: 120,
  last_device_seq: 57,
  last_receipt_number: 11,
  side: [DAWA_SIDE],
  payment_account: [DAWA_DRAWER],
  staff: [ASHA],
  setting: [IDLE_15],
  tag: [CHAKULA],
  product: [PUMBA],
  product_side: [PUMBA_ON_DAWA],
  product_tag: [PUMBA_TAGGED],
  selling_unit: [PUMBA_KILO],
  price: [KILO_1400],
  batch: [DIP_LOT],
  stock_balance: [PUMBA_STOCK],
  drawer_session: [DAWA_OPENED],
  setting_keys: [IDLE_RULE],
};
