// sales.ts — a made-up shop's sales, for tests: a period's totals, a day's sales and one sale as the server answers them
// (SALE-17), its laptops with when each last sent, and who may see them. Tests only. Fake data: every name, product,
// price and id is made up.
import type { components } from "@/api/schema";
import { DAWA, VYAKULA, whoIsHere } from "@/test/devices";

export type SaleTotals = components["schemas"]["SaleTotalsAnswer"];
export type SaleRow = components["schemas"]["SaleRow"];
export type Sale = components["schemas"]["Sale"];
type SalesPage = components["schemas"]["PaginatedSaleRowList"];
export type Laptop = components["schemas"]["DeviceHealth"];

/** The reads' addresses, as the tests answer them. */
export const TOTALS_ROUTE = "/api/v1/sales/totals/";
export const SALES_ROUTE = "/api/v1/sales/sales/";
export const saleRoute = (id: string) => `${SALES_ROUTE}${id}/`;
export const LAPTOPS_ROUTE = "/api/v1/people/devices/health/";

/** The shop's today in these tests: Wednesday 23 December 2026. */
export const TODAY = "2026-12-23";

/** The owner: report.view on the whole shop, which the server also counts on every side. */
export const SEES_SALES: components["schemas"]["WhoIsHere"] = {
  ...whoIsHere([]),
  permissions: {
    whole_shop: ["report.view"],
    sides: [
      { ...DAWA, permissions: ["report.view"] },
      { ...VYAKULA, permissions: ["report.view"] },
    ],
  },
};

/** A day's totals, as Jack saw them drawn: 281,500 from the two sides, unless told otherwise. */
export function dayTotals(
  day: string,
  fields: Partial<SaleTotals> = {},
): SaleTotals {
  return {
    first: day,
    last: day,
    today: TODAY,
    count: 5,
    total: "281500.00",
    sides: [
      { id: DAWA.id, name: "Dawa", count: 3, total: "66500.00" },
      { id: VYAKULA.id, name: "Vyakula", count: 2, total: "215000.00" },
    ],
    rows: [{ date: day, count: 5, total: "281500.00" }],
    ...fields,
  };
}

/** A day nobody sold: both sides at 0, as the server lists a side in use whether or not it sold. */
export function nothingSold(day: string): SaleTotals {
  return dayTotals(day, {
    count: 0,
    total: "0.00",
    sides: [
      { id: DAWA.id, name: "Dawa", count: 0, total: "0.00" },
      { id: VYAKULA.id, name: "Vyakula", count: 0, total: "0.00" },
    ],
    rows: [],
  });
}

let made = 0;

/** One line of the day's list: Asha's sale at 12:03 in Arusha, three syringes and a dog soap, unless told otherwise. */
export function saleRow(fields: Partial<SaleRow> = {}): SaleRow {
  made += 1;
  return {
    id: `019a9100-0000-7000-8000-${String(made).padStart(12, "0")}`,
    number: `D1-${String(made).padStart(4, "0")}`,
    made_at: "2026-12-23T09:03:00Z",
    by: "Asha",
    side: "Dawa",
    total: "5500.00",
    lines: [
      {
        product: "Sindano 5 ml",
        quantity: "3.000",
        word_one: "kipande",
        word_many: "vipande",
      },
      {
        product: "Sabuni ya mbwa",
        quantity: "1.000",
        word_one: "kipande",
        word_many: "vipande",
      },
    ],
    ...fields,
  };
}

/** One sale, whole, as its own page asks for it: Asha's at 12:03, three syringes at 500 and a dog soap at 4,000, paid in
 * cash, unless told otherwise. */
export function wholeSale(fields: Partial<Sale> = {}): Sale {
  return {
    id: "019a9100-0000-7000-8000-00000000d114",
    number: "D1-0014",
    made_at: "2026-12-23T09:03:00Z",
    by: "Asha",
    side: "Dawa",
    total: "5500.00",
    lines: [
      {
        product: "Sindano 5 ml",
        unit: "Kipande",
        quantity: "3.000",
        unit_price: "500.00",
        total: "1500.00",
      },
      {
        product: "Sabuni ya mbwa",
        unit: "Kipande",
        quantity: "1.000",
        unit_price: "4000.00",
        total: "4000.00",
      },
    ],
    payments: [{ method: "cash", amount: "5500.00" }],
    ...fields,
  };
}

/** One page of a day's sales, the last unless `next` names the one after it. */
export function salesPage(
  rows: SaleRow[],
  { next = null }: { next?: string | null } = {},
): SalesPage {
  return { next, previous: null, results: rows };
}

/** December's totals so far, a row per day that sold, newest first: 700,000 from two days, unless told otherwise. */
export function decemberTotals(fields: Partial<SaleTotals> = {}): SaleTotals {
  return dayTotals(TODAY, {
    first: "2026-12-01",
    last: "2026-12-31",
    count: 9,
    total: "700000.00",
    sides: [
      { id: DAWA.id, name: "Dawa", count: 5, total: "120000.00" },
      { id: VYAKULA.id, name: "Vyakula", count: 4, total: "580000.00" },
    ],
    rows: [
      { date: "2026-12-23", count: 5, total: "281500.00" },
      { date: "2026-12-14", count: 4, total: "418500.00" },
    ],
    ...fields,
  });
}

/** The year's totals so far, a row per month that sold, newest first. */
export function yearTotals(): SaleTotals {
  return dayTotals(TODAY, {
    first: "2026-01-01",
    last: "2026-12-31",
    count: 1290,
    total: "5650000.00",
    sides: [
      { id: DAWA.id, name: "Dawa", count: 1200, total: "650000.00" },
      { id: VYAKULA.id, name: "Vyakula", count: 90, total: "5000000.00" },
    ],
    rows: [
      { date: "2026-12-01", count: 9, total: "700000.00" },
      { date: "2026-11-01", count: 1281, total: "4950000.00" },
    ],
  });
}

/** One of the shop's laptops, as Hali ya vifaa's route answers it: Dawa's, which sent at 12:05 in Arusha, unless told
 * otherwise. */
export function laptop(fields: Partial<Laptop> = {}): Laptop {
  made += 1;
  return {
    id: `019a5e00-0000-7000-8000-${String(made).padStart(12, "0")}`,
    name: "Laptop ya Dawa",
    code: 1,
    home_side: DAWA.id,
    status: "active",
    last_synced_at: "2026-12-23T09:05:00Z",
    unsent_count: 0,
    app_version: "995a337",
    clock_error_seconds: 0,
    outages: [],
    ...fields,
  };
}
