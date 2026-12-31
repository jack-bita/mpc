// bootstrap.ts — a laptop's first full copy of its shop's lists (SYNC-7, 03 §6.4).
//
// A laptop just registered holds nothing: no sides, no staff, no rules, so no counter screen can work.
// The bootstrap asks for everything at once, `GET /api/sync/v1/bootstrap/`, with the cursor that copy is
// valid at, and saves it all. From then on, pulls bring only what changed after that cursor (pull.ts).
// The answer also says where the laptop's own count stands, so its next record carries on from there,
// never from 1 again (SYNC-8); and where its receipts stand, so no customer gets a number twice (SALE-4).
//
// The server reads its cursor first and then the lists, so the lists may already hold a change numbered
// after it. That change comes again in the first pull, which saves the record as it is then: nothing is
// lost, and a record saved twice is still one record.
//
// The answer names its shop, and only that shop's database is filled; and the lowest app number the
// server serves, so an app below it fills nothing and updates first (SYNC-13).
import { api } from "@/api/client";
import { APP_NUMBER } from "@/lib/version";

import { databaseName, type ShopDatabase } from "../db";
import { dropOutdatedChecks } from "../pin";
import { syncAnswer, syncCallLimit } from "./answer";
import { keepOnThisPage } from "./page-place";
import { AppTooOld } from "./pull";
import {
  CURSOR,
  LAST_DEVICE_SEQ,
  LAST_RECEIPT_NUMBER,
  readCursor,
  readLastDeviceSeq,
  readLastReceiptNumber,
  REFILL_NEEDED,
} from "./meta";

/** The server's copy is of another shop than this database's: the laptop was paired to another shop
 * since it last learned its own. Not the server's answer to a bad ask, and nothing the shop can put right,
 * so the console says it (triggers.tsx). */
export class WrongShop extends Error {
  constructor(answerShop: string, database: string) {
    super(`A copy of shop ${answerShop} for the database ${database}.`);
    this.name = "WrongShop";
  }
}

/** Whether this database still needs a copy: it has no cursor yet, or no number of its own, or a
 * database version asked for it to be filled again (REFILL_NEEDED, CAT-6). A laptop filled before the
 * bootstrap named its last number (SYNC-7's) has a cursor but no number, and could never save a document
 * (outbox.ts): it is filled again, once, which is safe, as a bootstrap empties each list before it fills
 * it and keeps the larger number. */
export async function needsBootstrap(db: ShopDatabase): Promise<boolean> {
  return (
    (await readCursor(db)) === null ||
    (await readLastDeviceSeq(db)) === null ||
    (await db.meta.get(REFILL_NEEDED)) !== undefined
  );
}

/**
 * Fills the database with the shop's lists, as the server has them now, and sets the cursor.
 *
 * The answer is asked for before the transaction opens. A Dexie transaction ends by itself as soon as it
 * waits on anything but the database, so a network call inside it would end it halfway.
 *
 * Then every list and the cursor are written in one transaction: all of it lands, or none of it. A tab
 * closed halfway leaves a database with no cursor, which simply asks again, never a half copy that the
 * app would take as whole. Each list is emptied first, so a laptop filled again (after a reset, SYNC-13)
 * keeps no record the server no longer sends.
 *
 * A refusal is thrown, after keeping a block or a "not registered" (answer.ts), and changes nothing.
 *
 * An app below the server's lowest app number is thrown too (AppTooOld, as a pull throws it), and
 * changes nothing: the sync tells it, and the app updates first (too-old.ts). An old tab's sync can reach
 * the bootstrap before its update, on a laptop with no copy yet; the old code has no drawer for the list a
 * newer release added, and would set the cursor past its lines for good.
 *
 * A copy of another shop is thrown too (WrongShop), and changes nothing. The answer is the shop of the
 * device key the browser sends now; this database is the shop the device's saved copy names (mpc.device,
 * perhaps from an earlier visit). A laptop paired to another shop between that copy and this call would
 * otherwise write the new shop's lists into the old shop's database, and its counter would show the wrong
 * shop's staff and rules. Pairing a working laptop again is refused (pairing.already_paired, 03 §5.9),
 * which makes that moment rare. The device check's next answer brings the new shop, whose own database
 * then fills.
 */
export async function bootstrap(db: ShopDatabase): Promise<void> {
  const copy = await syncAnswer(
    api.GET("/api/sync/v1/bootstrap/", { signal: syncCallLimit() }),
    keepOnThisPage,
  );
  // Before the transaction: a copy for another shop writes nothing at all. Each database is named by its
  // shop's id (db.ts), so the name says whose it is.
  if (databaseName(copy.shop) !== db.name)
    throw new WrongShop(copy.shop, db.name);
  if (copy.min_app_version > APP_NUMBER)
    throw new AppTooOld(
      `The server serves app number ${copy.min_app_version} and up; this app is ${APP_NUMBER}.`,
    );

  await db.transaction(
    "rw",
    [
      db.side,
      db.payment_account,
      db.staff,
      db.setting,
      db.setting_keys,
      db.tag,
      db.product,
      db.product_side,
      db.product_tag,
      db.selling_unit,
      db.price,
      db.batch,
      db.stock_balance,
      db.drawer_session,
      db.meta,
      db.pending_effects,
      db.pin_checks,
    ],
    async () => {
      // One line per list, by the list's code, which is also its drawer's name (db.ts).
      await db.side.clear();
      await db.side.bulkPut(copy.side);
      await db.payment_account.clear();
      await db.payment_account.bulkPut(copy.payment_account);
      await db.staff.clear();
      await db.staff.bulkPut(copy.staff);
      // The laptop's own checks aren't emptied with the lists: a person whose PIN is the same keeps
      // logging in offline. Only those the new copy no longer matches go (SYNC-10).
      await dropOutdatedChecks(db);
      await db.setting.clear();
      await db.setting.bulkPut(copy.setting);
      await db.setting_keys.clear();
      await db.setting_keys.bulkPut(copy.setting_keys);
      // The product list (CAT-6).
      await db.tag.clear();
      await db.tag.bulkPut(copy.tag);
      await db.product.clear();
      await db.product.bulkPut(copy.product);
      await db.product_side.clear();
      await db.product_side.bulkPut(copy.product_side);
      await db.product_tag.clear();
      await db.product_tag.bulkPut(copy.product_tag);
      await db.selling_unit.clear();
      await db.selling_unit.bulkPut(copy.selling_unit);
      await db.price.clear();
      await db.price.bulkPut(copy.price);
      // The stock (STK-2).
      await db.batch.clear();
      await db.batch.bulkPut(copy.batch);
      await db.stock_balance.clear();
      await db.stock_balance.bulkPut(copy.stock_balance);
      // The open cash drawers (CASH-1).
      await db.drawer_session.clear();
      await db.drawer_session.bulkPut(copy.drawer_session);
      // The laptop's own count: the server's, unless this laptop is ahead of it. Filled again (SYNC-13)
      // with records still waiting in its outbox, it has numbered past what the server has seen, and the
      // server's number would hand one of them out a second time.
      const mine = (await readLastDeviceSeq(db)) ?? 0;
      await db.meta.put({
        key: LAST_DEVICE_SEQ,
        value: Math.max(mine, copy.last_device_seq),
      });
      // And its receipts' count, for the same reason: sales still waiting here took numbers the server hasn't seen
      // (SALE-4). A server put back to the release before it sends no count, whatever the type says: the laptop's own
      // stands then, as the largest of a number and nothing is NaN.
      const given: number | undefined = copy.last_receipt_number;
      await db.meta.put({
        key: LAST_RECEIPT_NUMBER,
        value: Math.max(await readLastReceiptNumber(db), given ?? 0),
      });
      // No double counting, as at each pull page (pull.ts, 03 §6.4): the totals above include every sale posted up to
      // this cursor, so its pending effects go with the old totals. A sale not sent yet has no number and stays, as
      // its bag is off the shelf and in no total (SALE-4).
      await db.pending_effects
        .where("posted_seq")
        .belowOrEqual(copy.cursor)
        .delete();
      // Last, inside the same transaction: the cursor says the copy is whole, and no refill waits any more.
      await db.meta.put({ key: CURSOR, value: copy.cursor });
      await db.meta.delete(REFILL_NEEDED);
    },
  );
}
