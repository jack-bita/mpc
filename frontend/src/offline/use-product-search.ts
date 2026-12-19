// use-product-search.ts — the counter's search, kept in step with the laptop's product list (CAT-7,
// 03 §5.14). Owns when the index is built: when a screen opens, and again whenever a pull changes one of
// the four drawers it reads.
//
// It reads through useLiveQuery, as reference.ts's hooks do: Dexie watches what the query read, and when
// a pull writes a product, a lebo, a lebo link or a side, the query runs again, and the index is built
// anew from what it read. So Meneja's new product, a renamed one, or a lebo's new other word is found at
// the counter after the laptop's next sync, with no reload; an archived one is gone. Counter screens read
// only the laptop's database (rule 5, ADR-0019): this calls no server.
//
// A screen tries a scan first (findByBarcode, search.ts), then the words (findProducts): SALE-3's.
import { useLiveQuery } from "dexie-react-hooks";
import { useMemo } from "react";

import { useThisDevice } from "@/features/devices/this-device";

import { readCatalog, searchIndex, type ProductSearch } from "./search";
import { useShopDatabase } from "./this-shop";

/** The search over this laptop's products, for its home side; undefined while the first read runs, or
 * on a laptop not registered, which has no shop and so no products. */
export function useProductSearch(): ProductSearch | undefined {
  const db = useShopDatabase();
  const side = useThisDevice()?.homeSide.id;

  // One read transaction, so the four drawers are seen as they stood together: a pull applies a page in
  // one transaction too, and a product never shows without the lebo the same page gave it. The list
  // carries the name of the database it came from: see below.
  const read = useLiveQuery(
    async () =>
      db === null
        ? undefined
        : {
            from: db.name,
            catalog: await db.transaction(
              "r",
              [db.product, db.tag, db.product_tag, db.product_side],
              () => readCatalog(db),
            ),
          },
    [db],
  );

  // Built only when what it reads changes, never at every draw: the live query gives a new list only
  // after a change, so typing a letter reuses the index. And only from this shop's own list: when the
  // laptop moves to another shop (another tab registers it), the live query keeps giving the old shop's
  // list for a draw or two, until its read of the new database ends, while the side is already the new
  // shop's. A list from another database is waited out, never shown.
  const fromThisShop = read !== undefined && read.from === db?.name;
  return useMemo(
    () =>
      !fromThisShop || side === undefined
        ? undefined
        : searchIndex(read.catalog, side),
    [fromThisShop, read, side],
  );
}
