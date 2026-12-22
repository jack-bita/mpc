// found.ts — what the Uza screen shows of each product a search found (SALE-3): its stock on this laptop's side,
// each of its vipimo with today's price, and whether it is sold on this side at all. It owns that read; the search
// itself is CAT-7's (search.ts), and how a line is added is the lines' own.
//
// Read from the laptop alone (rule 5, ADR-0019), in one read transaction, live: a pull that brings a new price, a
// new stock total or a new kipimo, or a sale kept here, while the list is on show redraws it, with no reload, as the
// search's own list does (use-product-search.ts).
import type { Big } from "big.js";
import { useLiveQuery } from "dexie-react-hooks";

import { useThisDevice } from "@/features/devices/this-device";
import { Decimal } from "@/lib/decimal";
import type {
  PriceRow,
  ProductRow,
  SellingUnitRow,
  ShopDatabase,
} from "@/offline/db";
import { priceOn } from "@/offline/prices";
import { useShopDay } from "@/offline/reference";
import { stockOf } from "@/offline/stock";
import { useShopDatabase } from "@/offline/this-shop";

/** One kipimo of a found product, with its price today: undefined when none has started, so it can't be sold
 * (CAT-6: a kipimo with no price is never given a guessed one). */
export interface FoundSize {
  unit: SellingUnitRow;
  price: PriceRow | undefined;
}

/** A found product, as the screen shows it. */
export interface FoundProduct {
  product: ProductRow;
  /** Its stock on this laptop's side, in its base unit (S2); below 0 too (D10). */
  stock: Big;
  /** Its vipimo, the biggest first, as its stock is written ("mifuko 26 + kilo 35.5"). */
  sizes: FoundSize[];
  /** Whether it is sold on this laptop's side. A product of another side is found too, below this side's
   * (CAT-7), as a customer at the Dawa counter may ask for pumba; but a sale here takes Dawa's stock, and the
   * server flags a product off its side (`not_for_sale`, SALE-15), so it can't be added. */
  onThisSide: boolean;
  /** The sides it is sold on, by id, so the screen can say where to send the customer. */
  sides: string[];
}

/**
 * The products, in the order given, each with what the screen shows: their vipimo with `day`'s price, their stock on
 * `side`, and the sides they are sold on. A product gone from the laptop meanwhile (archived by a pull) is left out,
 * as stockOf answers nothing for it: the counter doesn't sell it.
 */
export async function readFound(
  db: ShopDatabase,
  products: readonly ProductRow[],
  side: string,
  day: string,
): Promise<FoundProduct[]> {
  const found: FoundProduct[] = [];
  for (const product of products) {
    const stock = await stockOf(db, product.id, side);
    if (stock === undefined) continue;
    const [units, sideRows] = await Promise.all([
      db.selling_unit.where("product").equals(product.id).toArray(),
      db.product_side.where("product").equals(product.id).toArray(),
    ]);
    const prices = await db.price
      .where("selling_unit")
      .anyOf(units.map((unit) => unit.id))
      .toArray();
    // Biggest first, by size in the base unit, compared in big.js: never as a float (rule 3).
    // Ties by name, so the list never jumps between two draws.
    const sizes = units
      .map((unit) => ({ unit, price: priceOn(prices, unit.id, day) }))
      .sort(
        (a, b) =>
          new Decimal(b.unit.factor).cmp(a.unit.factor) ||
          a.unit.name.localeCompare(b.unit.name),
      );
    const sides = sideRows.map((row) => row.side);
    found.push({
      product,
      stock,
      sizes,
      onThisSide: sides.includes(side),
      sides,
    });
  }
  return found;
}

/** What the screen shows of `products`, with the very list it answers (`of`), as a read keeps its last answer while the
 * next is read: the screen tells which text the list on show belongs to by it. Undefined while it is read, or while
 * the laptop, its side or the shop's day isn't known yet. */
export function useFound(
  products: readonly ProductRow[] | undefined,
): { of: readonly ProductRow[]; found: FoundProduct[] } | undefined {
  const db = useShopDatabase();
  const side = useThisDevice()?.homeSide.id;
  const day = useShopDay();
  return useLiveQuery(
    async () =>
      db === null ||
      products === undefined ||
      side === undefined ||
      day === undefined
        ? undefined
        : db.transaction(
            "r",
            [
              db.product,
              db.stock_balance,
              db.pending_effects, // stockOf adds what was sold here since (SALE-4)
              db.selling_unit,
              db.product_side,
              db.price,
            ],
            async () => ({
              of: products,
              found: await readFound(db, products, side, day),
            }),
          ),
    [db, products, side, day],
  );
}
