// stock.ts — made-up answers of GET /api/v1/inventory/stock/ for Mzigo's tests (STK-10): a line of the list, and a page of
// it. Tests only. Fake data: the made-up MPC of devices.ts, with made-up products and lots.
import type { components } from "@/api/schema";

type StockRow = components["schemas"]["StockRow"];
type StockAnswer = components["schemas"]["StockAnswer"];

/** The list's address, as the tests answer it. */
export const STOCK_ROUTE = "/api/v1/inventory/stock/";

/** A bottle, counted whole: Dawa's own word for most of its shelf. `factor`: how much of the base unit is in one. */
export const bottleOf = (factor: string) => ({
  factor,
  word_one: "chupa",
  word_many: "chupa",
  is_weighed: false,
  is_default: true,
});

let made = 0;

/** A line of the list: Amitraz, 41 bottles of 100 ml, with no lots, unless told otherwise. Each its own id. */
export function stockRow(fields: Partial<StockRow> = {}): StockRow {
  made += 1;
  return {
    id: `019a9200-0000-7000-8000-${String(made).padStart(12, "0")}`,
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
