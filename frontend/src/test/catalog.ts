// catalog.ts — a made-up shop's product list as the Dawa laptop keeps it after a sync (CAT-6): products,
// their lebo, the sides that sell them and each side's shelf label; for the counter's search (CAT-7).
// Tests only. Fake data: every product, brand, id and shelf here is made up.
//
// What the search must tell apart, in one small shop:
//   Tikimaliza 100 ml   lebo Kupe + brand Shamba Pharma, Dawa shelf B7
//   Dipshamba 1 L       lebo Kupe, Dawa shelf B8
//   Dawa ya minyoo      no lebo, Dawa shelf C1: "dawa" alone, never "kupe"
//   Pumba ya mahindi    lebo "Chakula cha ng'ombe", Dawa shelf A3 and Vyakula shelf F9 (shop-lists.ts)
//   Pamba ya kufungia   one letter off "pumba", so a close match must never come beside a sure one
//   an archived product: gone from the product drawer, its lebo link and side left behind (CAT-6's note)
import type { components } from "@/api/schema";
import type { Catalog } from "@/offline/search";
import type { ShopDatabase } from "@/offline/db";

import { DAWA, VYAKULA } from "./devices";
import { CHAKULA, PUMBA, PUMBA_ON_DAWA, PUMBA_TAGGED } from "./shop-lists";

type Schemas = components["schemas"];

/** An id of this file's own: the 3xx block, so it never meets shop-lists.ts's 2xx. */
function id(n: number): string {
  return `019a5e00-0000-7000-8000-000000000${String(n)}`;
}

/** A product as the laptop keeps it, nothing tracked, no barcode, unless told otherwise. */
export function product(
  n: number,
  name: string,
  fields: Partial<Schemas["ProductRecord"]> = {},
): Schemas["ProductRecord"] {
  return {
    id: id(n),
    name,
    other_names: [],
    base_unit: "pcs",
    barcodes: [],
    tracks_batches: false,
    prescription_only: false,
    photo: null,
    ...fields,
  };
}

/** The product sold on a side, with that side's shelf label. */
export function onSide(
  n: number,
  item: Schemas["ProductRecord"],
  side: string,
  shelf: string,
): Schemas["ProductSideRecord"] {
  return { id: id(n), product: item.id, side, shelf_label: shelf };
}

/** The lebo on a product. */
export function tagged(
  n: number,
  item: Schemas["ProductRecord"],
  tag: Schemas["TagRecord"],
): Schemas["ProductTagRecord"] {
  return { id: id(n), product: item.id, tag: tag.id };
}

export const KUPE: Schemas["TagRecord"] = {
  id: id(300),
  group: "use",
  name: "Kupe",
  synonyms: ["dawa ya kupe", "tick", "ticks"],
};

export const SHAMBA_PHARMA: Schemas["TagRecord"] = {
  id: id(301),
  group: "brand",
  name: "Shamba Pharma",
  synonyms: [],
};

export const TIKIMALIZA = product(310, "Tikimaliza 100 ml", {
  other_names: ["dawa ya kuogesha"],
});
export const DIPSHAMBA = product(311, "Dipshamba 1 L");
export const MINYOO = product(312, "Dawa ya minyoo ya kuku");
export const PAMBA = product(313, "Pamba ya kufungia");
/** Archived: never in the product drawer, but its lebo link and side are (CAT-6 keeps them). */
export const ARCHIVED = product(314, "Kupekwisha 50 ml");

/** Pumba is also sold on Vyakula, on that side's own shelf. */
export const PUMBA_ON_VYAKULA = onSide(320, PUMBA, VYAKULA.id, "F9");

/** The whole list, as the laptop's four drawers hold it. */
export function shopCatalog(): Catalog {
  return {
    product: [TIKIMALIZA, DIPSHAMBA, MINYOO, PUMBA, PAMBA],
    tag: [KUPE, SHAMBA_PHARMA, CHAKULA],
    product_tag: [
      tagged(330, TIKIMALIZA, KUPE),
      tagged(331, TIKIMALIZA, SHAMBA_PHARMA),
      tagged(332, DIPSHAMBA, KUPE),
      PUMBA_TAGGED,
      tagged(333, ARCHIVED, KUPE),
    ],
    product_side: [
      onSide(340, TIKIMALIZA, DAWA.id, "B7"),
      onSide(341, DIPSHAMBA, DAWA.id, "B8"),
      onSide(342, MINYOO, DAWA.id, "C1"),
      PUMBA_ON_DAWA,
      PUMBA_ON_VYAKULA,
      onSide(343, PAMBA, DAWA.id, "C2"),
      onSide(344, ARCHIVED, DAWA.id, "B9"),
    ],
  };
}

/** Writes the list into a laptop's database, as a sync leaves it. */
export async function theLaptopSells(
  db: ShopDatabase,
  catalog: Catalog = shopCatalog(),
): Promise<void> {
  await db.product.bulkPut(catalog.product);
  await db.tag.bulkPut(catalog.tag);
  await db.product_tag.bulkPut(catalog.product_tag);
  await db.product_side.bulkPut(catalog.product_side);
}
