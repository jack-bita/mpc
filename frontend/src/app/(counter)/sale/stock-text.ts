// stock-text.ts — a product's stock as the Uza screen writes it (SALE-3): "mifuko 26 + kilo 35.5", in its vipimo,
// biggest first, with the base unit's words from the books. The writing is formatStock's (STK-2); this only gathers
// what it needs, so the search's list and a line's warning write the same stock the same way.
import type { Big } from "big.js";

import { formatStock } from "@/lib/format";
import type { UnitCode } from "@/lib/units";
import type { ProductRow, SellingUnitRow } from "@/offline/db";
import { baseWords, stockUnits } from "@/offline/stock";

/** The root word book's translator, as use-intl gives it with no section: only the keys this reads, `stock.part` and
 * the base units' words (baseWords), so a key renamed in the books fails the type check here. */
type Words = ((
  key: "stock.part",
  values: { count: string; unit: string },
) => string) &
  Parameters<typeof baseWords>[1];

export function stockText(
  stock: Big,
  product: ProductRow,
  units: readonly SellingUnitRow[],
  words: Words,
): string {
  return formatStock(
    stock,
    stockUnits(units),
    baseWords(product.base_unit as UnitCode, words),
    (part) => words("stock.part", part),
  );
}
