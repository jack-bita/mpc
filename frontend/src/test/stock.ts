// stock.ts — made-up answers of GET /api/v1/inventory/stock/ for Mzigo's tests (STK-10): a line of the list, a page of
// it, and one product whole, side by side with its lots; and of what expires soon (STK-11). Tests only. Fake data: the
// made-up MPC of devices.ts, with made-up products and lots.
import type { components } from "@/api/schema";

import { DAWA } from "./devices";

export type ProductStock = components["schemas"]["ProductStock"];
type SideStock = components["schemas"]["SideStock"];
type LotLeft = components["schemas"]["LotLeft"];
type StockRow = components["schemas"]["StockRow"];
type StockAnswer = components["schemas"]["StockAnswer"];
type ExpiringLot = components["schemas"]["ExpiringLot"];
type ExpiringAnswer = components["schemas"]["ExpiringAnswer"];

/** The list's address, as the tests answer it. */
export const STOCK_ROUTE = "/api/v1/inventory/stock/";
/** One product's. */
export const stockRouteOf = (id: string) => `${STOCK_ROUTE}${id}/`;

/** What expires soon. */
export const EXPIRING_ROUTE = `${STOCK_ROUTE}expiring/`;

/** A bottle, counted whole: Dawa's own word for most of its shelf. `factor`: how much of the base unit is in one. */
export const bottleOf = (factor: string) => ({
  factor,
  word_one: "chupa",
  word_many: "chupa",
  is_weighed: false,
  is_default: true,
});

let made = 0;
const newId = () => {
  made += 1;
  return `019a9200-0000-7000-8000-${String(made).padStart(12, "0")}`;
};

/** A line of the list: Amitraz, 41 bottles of 100 ml, with no lots, unless told otherwise. Each its own id. */
export function stockRow(fields: Partial<StockRow> = {}): StockRow {
  return {
    id: newId(),
    name: "Amitraz 12.5% 100 ml",
    sold_here: true,
    base_unit: "L",
    units: [bottleOf("0.100")],
    quantity: "4.100",
    lots: 0,
    first_expiry: null,
    ...fields,
  };
}

/** One page of the list, the only one unless told, on 24 Dec 2026, its products found, not only come close. */
export function stockAnswer(
  rows: StockRow[],
  fields: Partial<StockAnswer> = {},
): StockAnswer {
  return {
    today: "2026-12-24",
    count: rows.length,
    page: 1,
    pages: 1,
    size: 20,
    close: false,
    rows,
    ...fields,
  };
}

/** One lot on a shelf: IVM-014, 8 bottles of 50 ml, ending on 18 Jan 2027, unless told otherwise. Each its own id. */
export function lotLeft(fields: Partial<LotLeft> = {}): LotLeft {
  return {
    id: newId(),
    lot_number: "IVM-014",
    expiry_date: "2027-01-18",
    quantity: "0.400",
    ...fields,
  };
}

/** What one side holds of a product: Dawa, 28 bottles of 50 ml, no lots, unless told otherwise. */
export function sideStock(fields: Partial<SideStock> = {}): SideStock {
  return {
    id: DAWA.id,
    name: DAWA.name,
    sold_here: true,
    quantity: "1.400",
    lots: [],
    ...fields,
  };
}

/** One product whole, on 24 Dec 2026: Ivermectin, on Dawa alone, with a page on Bidhaa. Its total is written by hand, as
 * the server adds it up and the page must not. */
export function productStock(fields: Partial<ProductStock> = {}): ProductStock {
  return {
    id: newId(),
    name: "Ivermectin 1% 50 ml",
    today: "2026-12-24",
    base_unit: "L",
    units: [bottleOf("0.050")],
    quantity: "1.400",
    on_bidhaa: true,
    sides: [sideStock()],
    ...fields,
  };
}

/** One lot near its date: Ivermectin's IVM-014 on Dawa's shelf, 8 bottles of 50 ml, 25 days left, unless told otherwise.
 * Each its own ids. */
export function expiringLot(fields: Partial<ExpiringLot> = {}): ExpiringLot {
  return {
    id: newId(),
    product: newId(),
    name: "Ivermectin 1% 50 ml",
    side: DAWA.name,
    lot_number: "IVM-014",
    expiry_date: "2027-01-18",
    days_left: 25,
    quantity: "0.400",
    base_unit: "L",
    units: [bottleOf("0.050")],
    ...fields,
  };
}

/** What expires soon, on 24 Dec 2026: these lots and no more, unless told otherwise. */
export function expiringAnswer(
  rows: ExpiringLot[],
  fields: Partial<ExpiringAnswer> = {},
): ExpiringAnswer {
  return { today: "2026-12-24", count: rows.length, rows, ...fields };
}
