// products.ts — made-up answers of GET /api/v1/catalog/products/ for Bidhaa's tests (CAT-3): a box of the list, a page
// of it, and a seller who may open it. Tests only. Fake data: the made-up MPC of devices.ts, its sides, made-up
// products.
import type { components } from "@/api/schema";

import { DAWA, whoIsHere } from "./devices";

type ProductLine = components["schemas"]["ProductLine"];

/** The list's address, as the tests answer it. */
export const PRODUCTS_ROUTE = "/api/v1/catalog/products/";

/** Neema, a seller on Dawa: she sees what Dawa sells. */
export const SELLER = whoIsHere([{ side: DAWA, permissions: ["sale.write"] }]);

let made = 0;

/** A box of the list: Pumba ya mahindi, on Vyakula, its bag at 65,000 today, unless told otherwise. Each its own id. */
export function productLine(fields: Partial<ProductLine> = {}): ProductLine {
  made += 1;
  return {
    id: `019a9000-0000-7000-8000-${String(made).padStart(12, "0")}`,
    name: "Pumba ya mahindi",
    other_names: ["pumba", "bran"],
    sides: ["Vyakula"],
    unit: "Mfuko 50 kg",
    retail: "65000.00",
    ...fields,
  };
}

/** One page of the list, the last unless `next` names the one after it; found, not only come close, unless told. */
export function productsPage(
  lines: ProductLine[],
  {
    next = null,
    close = false,
  }: { next?: string | null; close?: boolean } = {},
): components["schemas"]["PaginatedProductLineList"] {
  return { next, previous: null, results: lines, close };
}
