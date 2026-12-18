// products.ts — made-up answers of GET /api/v1/catalog/products/ for Bidhaa's tests (CAT-3): a box of the list, a page
// of it, and a seller who may open it; and one product in full, as its own page reads it (CAT-4). The shop's Lebo, as
// GET /api/v1/catalog/tags/ answers them (CAT-10). Tests only. Fake data: the made-up MPC of devices.ts, its sides,
// made-up products and tags.
import type { components } from "@/api/schema";

import { DAWA, VYAKULA, whoIsHere } from "./devices";

type ProductLine = components["schemas"]["ProductLine"];
type Product = components["schemas"]["Product"];
type ShopTags = components["schemas"]["ShopTags"];
type ShopTag = components["schemas"]["ShopTag"];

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
    // No photo yet (CAT-8): a box with none shows none.
    photo: null,
    ...fields,
  };
}

/** One page of the list, the last unless `next` names the one after it; found, not only come close, and no product
 * stopped (CAT-9), unless told. */
export function productsPage(
  lines: ProductLine[],
  {
    next = null,
    close = false,
    stopped = 0,
  }: { next?: string | null; close?: boolean; stopped?: number } = {},
): components["schemas"]["PaginatedProductLineList"] {
  return { next, previous: null, results: lines, close, stopped };
}

/** One product's own address, as the tests answer it. */
export function productRoute(id: string): string {
  return `${PRODUCTS_ROUTE}${id}/`;
}

/** Pumba ya mahindi in full (E1, E2): on Vyakula, counted in kg, tagged Ng'ombe, its bag at 65,000 (jumla 62,000,
 * floor 60,000) and its kilo at 1,400, weighed, neither with a price to come; one the person may change (CAT-9), and
 * whose prices they may change, with no buying price shown (CAT-5); unless told otherwise. */
export function product(fields: Partial<Product> = {}): Product {
  return {
    id: "019a9000-0000-7000-8000-00000000aaaa",
    version: 1,
    name: "Pumba ya mahindi",
    other_names: ["pumba", "bran"],
    base_unit: "kg",
    tracks_batches: false,
    prescription_only: false,
    status: "active",
    sides: [{ id: VYAKULA.id, name: VYAKULA.name }],
    tags: [
      {
        id: "019a9000-0000-7000-8000-00000000bbbb",
        group: "animal",
        name: "Ng'ombe",
      },
    ],
    units: [
      {
        id: "019a9000-0000-7000-8000-00000000cccc",
        version: 1,
        name: "Mfuko 50 kg",
        word_one: "mfuko",
        word_many: "mifuko",
        factor: "50.000",
        is_weighed: false,
        is_default: true,
        retail: "65000.00",
        jumla: "62000.00",
        floor: "60000.00",
        // CAT-5: no price to come.
        coming: [],
      },
      {
        id: "019a9000-0000-7000-8000-00000000dddd",
        version: 1,
        name: "Kilo",
        word_one: "kilo",
        word_many: "kilo",
        factor: "1.000",
        is_weighed: true,
        is_default: false,
        retail: "1400.00",
        jumla: null,
        floor: null,
        coming: [],
      },
    ],
    // CAT-11: no kipimo stopped; its Vyakula row, shelf Rafu 2, which the person may change; nowhere else to put it.
    stopped_units: [],
    side_rows: [
      {
        id: "019a9000-0000-7000-8000-00000000eeee",
        version: 1,
        side_id: VYAKULA.id,
        side_name: VYAKULA.name,
        sold_here: true,
        shelf_label: "Rafu 2",
        reorder_level: "5.000",
        reorder_qty: null,
        may_change: true,
      },
    ],
    sides_to_put_on: [],
    // CAT-9: the person may change it, and its base unit is kept, as its bag counts in kg; CAT-11: and add a kipimo.
    may_change: true,
    may_add_unit: true,
    base_unit_fixed: true,
    // Sold today: no stop (CAT-9).
    stopped_at: null,
    stopped_reason: null,
    // No photo yet (CAT-8): its Picha card says Hakuna picha.
    photo: null,
    // CAT-5: the person may change its prices, and sees no buying price, as one without cost.view.
    may_change_prices: true,
    buying: null,
    may_set_cost: false,
    ...fields,
  };
}

/** The shop's Lebo's address, as the tests answer it. */
export const TAGS_ROUTE = "/api/v1/catalog/tags/";

/** GET tags/'s answer: each tag given, with no synonyms and at version 1 unless it says, and what the person may do,
 * Meneja's both unless told. */
export function shopTags(
  tags: (Pick<ShopTag, "id" | "group" | "name"> & Partial<ShopTag>)[],
  may: Partial<Pick<ShopTags, "may_add" | "may_change">> = {},
): ShopTags {
  return {
    tags: tags.map((tag) => ({ synonyms: [], version: 1, ...tag })),
    may_add: true,
    may_change: true,
    ...may,
  };
}
