// db.ts — the device database: one IndexedDB database per shop on this device, opened with Dexie
// (SYNC-6, 03 §6.1).
//
// It owns the list of drawers (Dexie calls them tables) and their versions. Every offline card reads
// and writes through it: the pull fills the server's drawers (SYNC-7), saveDocument() writes a document
// and its outbox row (SYNC-8), the offline PIN check keeps its values here (SYNC-10), the laptop its
// offline periods until a push takes them (SYNC-14), and its photos until each goes up after its record
// (CTRL-6); and the workers' photos come down to it, for their tiles (PPL-14); and the shop's product list,
// which the counter sells from (CAT-6), and its stock, the drugs' batches and every total (STK-2); and the
// shop's cash drawers that are open, the real ones with money in them (CASH-1).
//
// One database per shop, named after the shop's id, so the practice shop or the demo never mixes with
// the live shop on one laptop. Which shop this device belongs to lives outside, in mpc.device
// (src/features/devices/this-device.ts): the shop must be known before its database can be opened,
// and meta keeps no copy of it.
//
// A change to the drawers is a new version at the end of VERSIONS, with an upgrade if old rows must
// change. An old version is never edited: a laptop already on it, full of unsent sales, could no longer
// move up. The same idea as a Django migration once it is on main.
import Dexie, { type EntityTable, type Transaction } from "dexie";

import type { components } from "@/api/schema";

import { REFILL_NEEDED } from "./sync/meta";

// The shapes the server sends (SYNC-2): its drawers keep each record exactly as it came.
type Schemas = components["schemas"];

/** One of the laptop's own notes, by name: the pull cursor, the server-time offset, the last server
 * time seen, the last record's number, a receipt counter (03 §6.1). Each card that keeps a note names
 * its key (sync/meta.ts). A reset of this database wipes the record number too, so it must never start
 * the count again from 1: the bootstrap that fills it again brings back the server's (SYNC-8). */
export interface MetaRow {
  key: string;
  value: string | number;
}

/** An offline PIN check value this device made itself at a person's online login (SYNC-10, 03 §5.9).
 * Never the server's PIN hash: nothing secret syncs. Its rules live in pin.ts. None of these fields is a
 * search key, so adding one needs no new version. */
export interface PinCheckRow {
  staff_id: string;
  /** 16 random bytes, as hex, made on this laptop for this one check. Not a secret: the check needs it
   * again offline. It makes two people with the same PIN, or one PIN on two laptops, give different
   * checks, so no list made in advance fits them. */
  salt: string;
  /** PBKDF2 with SHA-256 of the PIN and the salt: 32 bytes, as hex. */
  check: string;
  /** How many turns of the blender made it. The check is read with the same number, so a later app
   * that makes new checks with more still reads the old ones. */
  iterations: number;
  /** The person's pin_changed_at when the value was made: a different one on their staff row drops it.
   * Null if their row on the laptop said no PIN yet: a row behind the server's, which the next sync
   * brings up to date, and the check with it. */
  pin_changed_at: string | null;
  /** Wrong tries since the last lock or right PIN, each counted before its check (pin.ts). */
  wrong_tries: number;
  /** How long the next lock lasts, in minutes: 1, then twice as long after each lock, up to 60. */
  next_lock_minutes: number;
  /** Until when, on this laptop's clock in ms, the person is locked here; null when they aren't. */
  locked_until: number | null;
}

/** A document made on this device: a clock-in now, a sale or a repayment later (03 §6.1). It holds
 * the push's envelope (03 §6.3) but its place in the line, device_seq, which its outbox row keeps. */
export interface DocumentRow {
  /** A UUIDv7 made here, so the server knows a resend as the same document (SYNC-4). */
  id: string;
  type: string;
  schema_version: number;
  /** This laptop's clock when it was made, with its zone (`Z`), as the push sends it (ATT-1). */
  client_time: string;
  /** The staff member who made it: the server checks they were working then (SYNC-5). */
  created_by: string;
  /** What the document says, in its type's shape. */
  payload: unknown;
  /** Only on a record a rescue file carried here from another laptop of the shop (SYNC-12, 03 §6.7): where
   * it was made and who loaded the file. The push sends it, so the server checks the record against the
   * laptop that made it. Not a search key, so adding it needs no new version. */
  carried_from?: CarriedFrom;
}

/** Where a carried record was made: the laptop, its number there, and the staff member who loaded the
 * rescue file on this laptop (the push's CarriedEnvelope). */
export interface CarriedFrom {
  device: string;
  device_seq: number;
  loaded_by: string;
}

/** One document not yet accepted (SYNC-8, 03 §6.2). Only unsent ones: an accepted document leaves
 * the outbox, with its posted_seq, for sent_archive, in one transaction, so a push can never send an
 * accepted one again as if it were waiting. The document itself stays in documents, for the screens. */
export interface OutboxRow {
  /** The document's own id: one outbox row per document. */
  id: string;
  type: string;
  /** Its place in the line: documents leave in this order, and no two share a number. */
  device_seq: number;
  /** Waiting to go, or set aside after an `invalid` answer for someone to look at. */
  status: "waiting" | "needs_attention";
  attempts: number;
  last_error: string | null;
}

/** A stock change of a document the server's own numbers don't include yet, so the screens count it (03 §6.1): a bag
 * of pumba sold here takes 50 kg off Dawa's shelf at once, with no internet (SALE-4). One row per line of the sale.
 * A customer's balance joins with DEBT-3, as fields of its own. */
export interface PendingEffectRow {
  id: string;
  document_id: string;
  /** Whose stock it changes, and on which side's shelf: stockOf (stock.ts) finds it by the two together. The side is
   * the one the sale was made on, as each side has a stock of its own (ADR-0003). */
  product: string;
  side: string;
  /** By how much, in the product's base unit (S2), as text like every quantity (rule 3): below 0 for goods that leave,
   * "-50.000" for a bag of 50 kg. */
  quantity: string;
  /** Its document's posted_seq, copied here when the document is accepted; null until then. Once the
   * pull's cursor reaches it, the server's own numbers include the change, so the row goes (sync rules). */
  posted_seq: number | null;
}

/** A document already sent, kept 30 days so it can be sent again after a server restore (03 §6.1). */
export interface SentDocumentRow extends DocumentRow {
  /** Its place in the line, from its outbox row, which is gone by now: a replay resends in this
   * order, as every push must (03 §6.3). */
  device_seq: number;
  sent_at: string;
  /** The shop's change number the server gave it when it was accepted: null when its save changed
   * nothing a laptop keeps a copy of (PushedDocument.posted_seq). Not a search key, so allowing null
   * needs no new version: only a drawer's name or its search keys do. */
  posted_seq: number | null;
}

/** One offline period of this laptop (SYNC-14, 03 §6.11): from when it lost the server to when it heard it
 * again, by its own clock, as the push reports it (`OutageEnvelope`). Its rules live in sync/outages.ts. */
export interface OutageRow {
  /** A UUIDv7 made here, so a period sent twice is kept once on the server (DeviceOutage). */
  id: string;
  /** When the laptop lost the server, by its clock, with its zone (`Z`). */
  started_at: string;
  /** When it heard the server again, or the last time the app saw it still cut off; null while the
   * period is still open. Only a closed period is sent. */
  ended_at: string | null;
  /** The last time an open app saw the laptop still cut off, by its clock (`Z`). Never sent: it is how a
   * period whose app was closed, or asleep, ends where the app last saw it, not when it opens again. */
  seen_at: string;
  /** True once a period the app lost sight of was closed at its last sight: its real end is unknown, as
   * the laptop went off or the app was closed (SYNC-14's review). Sent with it. Not a search key, so adding
   * it needs no new version. */
  end_unknown: boolean;
}

/** The kinds of photo a laptop takes: Asha's face as she clocks in (ATT-3). The server's list has one more, the
 * worker's photo, taken on an office screen (PPL-9), never here. The supplier's paper joins with STK-4. */
export type PhotoKind = "clock_photo";

/** What a photo may be: the two types the server keeps, each known by its first bytes (CTRL-3). */
export type PhotoType = "image/jpeg" | "image/webp";

/** A photo taken on this laptop, waiting to go up once its record is in (CTRL-6, 03 §5.13). Written with its
 * record, in one transaction (saveDocument), and taken off the laptop once the server has kept it. Its rules live
 * in attachments.ts. The label's fields (id to sha256) are the ones its record names, as the server checks the file
 * against them. Its bytes wait beside it, in attachment_bytes, by the same id. */
export interface AttachmentFileRow {
  /** A UUIDv7 made here: the id its record's label names, and the address it goes up to. */
  id: string;
  kind: PhotoKind;
  content_type: PhotoType;
  /** In bytes, at most 1 MB (LARGEST_PHOTO). */
  size: number;
  /** The file's SHA-256, as 64 lower-case hex digits. */
  sha256: string;
  /** The record it travels with: it goes only once the server has accepted that record, as the server writes
   * its row with the record (CTRL-3). */
  document_id: string;
  /** Its record's place in the line: photos go in their records' order, oldest first. */
  device_seq: number;
  /** Waiting to go, or set aside after a refusal, which no resend would change. */
  state: "waiting" | "set_aside";
  /** How many times it was sent and not kept: each makes its next wait longer (sync/attachments.ts). */
  tries: number;
  /** The server's code for its last refusal (`attachment.too_big`); null until one came, and after a send that got
   * no answer at all. */
  last_error: string | null;
  /** Until when, on this laptop's clock in ms, it waits after a send that failed; null when it doesn't. Not a search
   * key: the few photos waiting are read in their order, and the ones still waiting skipped. */
  wait_until: number | null;
}

/** A photo's bytes, beside its row in attachment_files, by the same id (CTRL-6). A drawer of their own, so a sync
 * reads the small rows of every waiting photo to find the ones ready to go, and the bytes of only the one it sends:
 * kept in the row, each sync would read every waiting photo whole, some 150 KB each, just to skip it, as a photo of
 * a record set aside is skipped for good. Written with its row, in one transaction, and deleted with it once the
 * server has kept the photo; a photo set aside keeps its bytes. */
export interface AttachmentBytesRow {
  id: string;
  /** The photo itself. Kept as its bytes, not as the camera's Blob: the bytes are read anyway, to work out the
   * label's SHA-256, and the tests' pretend database (fake-indexeddb) hands a Blob back empty, so a test of a
   * Blob would prove nothing. A browser keeps either alike. */
  bytes: ArrayBuffer;
}

/** A worker's photo, for their tile on the PIN screen, offline too (PPL-14, 03 §5.13): the one their staff row names,
 * by that id. Fetched once from the server at the end of a sync, and dropped once no row names it any more: a photo
 * replaced, one taken off, a worker who left. Its rules live in sync/staff-photos.ts. */
export interface StaffPhotoRow {
  /** The photo's id, as the staff row names it. A changed photo is a new id, never the same one again, so a photo
   * kept here never needs asking for twice. */
  id: string;
  /** By the photo's first bytes, read as it came: what the tile tells the browser it is. */
  content_type: PhotoType;
  /** The photo itself, as its bytes, for the reason AttachmentBytesRow's are. */
  bytes: ArrayBuffer;
}

/** One step in the database's life: its number, its drawers, and an upgrade if old rows must change.
 * A drawer set to null is removed in that step. */
export interface Version {
  version: number;
  stores: Record<string, string | null>;
  upgrade?: (tx: Transaction) => Promise<void>;
}

/** Every version, in order. Add new ones at the end; never edit one already on main (sync rules). */
export const VERSIONS: readonly Version[] = [
  {
    version: 1,
    stores: {
      // The laptop's own notes, one per name.
      meta: "key",
      // What the server sends, one drawer per list of the bootstrap (SYNC-2), so a pull's `entity`
      // names its drawer (SYNC-7). Products, contacts and the rest come with their cards, as new versions.
      side: "id",
      payment_account: "id",
      staff: "id",
      // A rule's rows are looked up by the rule's name (get_setting's order, SYNC-7). Not by name and
      // side together: a shop-wide row's side is null, and IndexedDB leaves a row out of a search key
      // it can't sort, so every shop-wide rule would vanish from that search and its default win.
      setting: "id, key",
      setting_keys: "key",
      // One check value per person (SYNC-10).
      pin_checks: "staff_id",
      // Everything made here, of every type. By type, and by type and time together, so a screen
      // reads one kind for one day (today's clock-ins, SYNC-11) without reading every day before it.
      documents: "id, type, [type+client_time]",
      // One row per unsent document. Unique device_seq: one number, one document (SYNC-4).
      // By status and number together, so the push reads what is waiting already in its order, and
      // the needs-attention list what was set aside.
      outbox: "id, &device_seq, [status+device_seq]",
      // By their document, to stamp its posted_seq on them when it is accepted; by that number, so
      // each pull drops the ones its cursor has passed in one step. A row whose number is still null
      // is left out of that search key, as IndexedDB leaves out what it can't sort, so a document
      // the server hasn't accepted keeps its effects.
      pending_effects: "id, document_id, posted_seq",
      // By when it was sent, so rows past 30 days can be cleared; by number, so a replay after a
      // server restore resends them in their order (03 §6.7).
      sent_archive: "id, sent_at, device_seq",
    },
  },
  {
    // SYNC-14: the laptop's offline periods, until a push has taken them (03 §6.11). A new drawer, empty on
    // every laptop, so no upgrade: the old drawers and their rows stay as they are. Found by id alone: an
    // open period is found by reading the few rows there are, as IndexedDB can't search a null.
    version: 2,
    stores: {
      outages: "id",
    },
  },
  {
    // CTRL-6: the photos that wait for their records (03 §5.13). Two new drawers, empty on every laptop, so no
    // upgrade, and no new bootstrap: they hold nothing the server sends. A photo's row by record, so a screen finds a
    // record's photos (ATT-3 shows today's clock-ins); by state and number together, so the send reads what is
    // waiting already in its records' order, as the push reads the outbox. Its bytes by its id alone.
    version: 3,
    stores: {
      attachment_files: "id, document_id, [state+device_seq]",
      attachment_bytes: "id",
    },
  },
  {
    // PPL-14: the workers' photos, for the tiles. A new drawer, empty on every laptop, so no upgrade. And the cursor
    // stays, so no new bootstrap: a new list from the server needs one (SYNC-13), but this is no list. A photo is
    // asked for once a staff row names it, and the rows go on coming as they did; until the first one does, a row
    // saved before this version names none. Losing the cursor would cost far more: a laptop with none shows no tiles
    // until its next sync, so one that updates and then loses the internet would let nobody in.
    version: 4,
    stores: {
      staff_photos: "id",
    },
  },
  {
    // CAT-6: the shop's product list, in six drawers, one per list the server adds, each named by its code
    // (pull.ts). New lists, unlike PPL-14's photos: this laptop's cursor may already be past their rows' change
    // lines, which the pull passed over while no laptop kept them, so they would never come. The upgrade leaves
    // a note (REFILL_NEEDED, sync/meta.ts), and the laptop bootstraps again at its next sync, which brings every
    // list whole, products and all (SYNC-13); its unsent work stays, as a bootstrap empties only the server's
    // lists. It keeps its cursor: a laptop with none shows no PIN tiles (staff-picker.tsx), and one updated
    // overnight and opened with no internet would let nobody clock in (CAT-6's review). Until that sync it
    // works from its old copy, with no products yet.
    //
    // Searched by: a product by any of its barcodes (`*`: one entry per barcode); where a product is sold and
    // its tags, by product; a kipimo by product and by barcode; a price by kipimo, for a day's price
    // (prices.ts) and a same-day fix (pull.ts).
    version: 5,
    stores: {
      tag: "id",
      product: "id, *barcodes",
      product_side: "id, product",
      product_tag: "id, product, tag",
      selling_unit: "id, product, barcode",
      price: "id, selling_unit",
    },
    upgrade: async (tx: Transaction) => {
      await tx.table("meta").put({ key: REFILL_NEEDED, value: 5 });
    },
  },
  {
    // STK-2: the shop's stock, in two drawers named by their lists' codes: the drugs' batches and the stock
    // totals. New lists, as CAT-6's were, so the same upgrade: a note to fill again at the next sync, which
    // brings both whole, the cursor and the unsent work kept, so the PIN tiles stay meanwhile (SYNC-13,
    // CAT-6's review).
    //
    // Searched by: a batch by product, for a sale's lots (SALE-8); a total by product and side together, as
    // the counter asks "how much pumba is on this side's shelf?" (stock.ts); and a total by its lot, as a sale
    // that picks the soonest expiry asks how much of that lot is left (SALE-8).
    version: 6,
    stores: {
      batch: "id, product",
      stock_balance: "id, [product+side], batch",
    },
    upgrade: async (tx: Transaction) => {
      await tx.table("meta").put({ key: REFILL_NEEDED, value: 6 });
    },
  },
  {
    // SALE-4: the pending effects found by product and side together, as the totals are, since each stock the counter
    // shows now adds them: a search result shows many products, and a laptop offline all day holds hundreds of effects.
    // The same drawer with one more search key, so every row stays; nothing wrote an effect before this version, so no
    // old row lacks the two. No note to fill again: it is no list of the server's, so no change line was missed.
    version: 7,
    stores: {
      pending_effects: "id, document_id, posted_seq, [product+side]",
    },
  },
  {
    // CASH-1: the shop's cash drawers that are open, one row per cash drawer and date, so one opened on a laptop is open
    // on the side's others too. A new list of the server's, so the same upgrade as CAT-6's and STK-2's: a note to fill
    // again at the next sync, the cursor and the unsent work kept, so the PIN tiles stay meanwhile (SYNC-13, CAT-6's
    // review).
    //
    // Searched by the drawer and the date together, as *Uza* asks "is Dawa's drawer open today?": yesterday's row,
    // which nobody counted, may still be here, and must never answer for today.
    version: 8,
    stores: {
      drawer_session: "id, [account+business_date]",
    },
    upgrade: async (tx: Transaction) => {
      await tx.table("meta").put({ key: REFILL_NEEDED, value: 8 });
    },
  },
];

/** Every drawer, typed: TypeScript knows the staff drawer holds staff rows, keyed by id. */
export type ShopDatabase = Dexie & {
  meta: EntityTable<MetaRow, "key">;
  side: EntityTable<Schemas["SideRecord"], "id">;
  payment_account: EntityTable<Schemas["PaymentAccountRecord"], "id">;
  staff: EntityTable<Schemas["StaffRecord"], "id">;
  setting: EntityTable<Schemas["SettingRecord"], "id">;
  setting_keys: EntityTable<Schemas["SettingKeyRecord"], "key">;
  tag: EntityTable<Schemas["TagRecord"], "id">;
  product: EntityTable<Schemas["ProductRecord"], "id">;
  product_side: EntityTable<Schemas["ProductSideRecord"], "id">;
  product_tag: EntityTable<Schemas["ProductTagRecord"], "id">;
  selling_unit: EntityTable<Schemas["SellingUnitRecord"], "id">;
  price: EntityTable<Schemas["PriceRecord"], "id">;
  batch: EntityTable<Schemas["BatchRecord"], "id">;
  stock_balance: EntityTable<Schemas["StockBalanceRecord"], "id">;
  drawer_session: EntityTable<Schemas["DrawerSessionRecord"], "id">;
  pin_checks: EntityTable<PinCheckRow, "staff_id">;
  documents: EntityTable<DocumentRow, "id">;
  outbox: EntityTable<OutboxRow, "id">;
  pending_effects: EntityTable<PendingEffectRow, "id">;
  sent_archive: EntityTable<SentDocumentRow, "id">;
  outages: EntityTable<OutageRow, "id">;
  attachment_files: EntityTable<AttachmentFileRow, "id">;
  attachment_bytes: EntityTable<AttachmentBytesRow, "id">;
  staff_photos: EntityTable<StaffPhotoRow, "id">;
};

/**
 * The shop's rows as this laptop keeps them, by name, for the counter screens (SALE-3): the very types the sync
 * brings, from the API's description. A counter screen may not import that description itself, not even its types,
 * as the counter's lint rule keeps every path to the API out (rule 5, `import-rule.test.ts`); so they come from here.
 */
export type SideRow = Schemas["SideRecord"];
export type StaffRow = Schemas["StaffRecord"];
export type ProductRow = Schemas["ProductRecord"];
export type ProductSideRow = Schemas["ProductSideRecord"];
export type SellingUnitRow = Schemas["SellingUnitRecord"];
export type PriceRow = Schemas["PriceRecord"];
export type PaymentAccountRow = Schemas["PaymentAccountRecord"];
export type DrawerSessionRow = Schemas["DrawerSessionRecord"];

/** The database's name in the browser: one per shop, by the shop's id, which never changes. */
export function databaseName(shopId: string): string {
  return `mpc-shop-${shopId}`;
}

/** A shop's database on this device. Dexie opens it at its first read or write, building or
 * upgrading it then: a laptop on an older version runs each newer step's upgrade, once, in order.
 * `versions` is for tests only, which stack a pretend later version on top of the real ones. */
export function openShopDatabase(
  shopId: string,
  versions: readonly Version[] = VERSIONS,
): ShopDatabase {
  const db = new Dexie(databaseName(shopId)) as ShopDatabase;
  for (const step of versions) {
    const declared = db.version(step.version).stores(step.stores);
    if (step.upgrade) declared.upgrade(step.upgrade);
  }
  return db;
}
