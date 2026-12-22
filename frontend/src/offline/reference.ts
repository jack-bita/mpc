// reference.ts — live hooks for the shop's lists on this laptop: sides, payment accounts, staff, a rule's
// value today (SYNC-7, 03 §6.1), and the shop's day itself (SALE-3).
//
// Counter screens read only the laptop's database, never the server (rule 5, ADR-0019), so they work the
// same offline. Each hook reads through useLiveQuery (dexie-react-hooks): Dexie watches what the query
// read, and when a pull changes it, the query runs again and the screen redraws. A name changed in the
// office shows at the counter after the next pull, with no reload.
//
// Each hook gives undefined while its first read runs, or while the device isn't registered; then the
// list, empty if the laptop holds none.
import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useState } from "react";

import type { components } from "@/api/schema";
import { useThisDevice } from "@/features/devices/this-device";

import { DAY_CHECK_EVERY } from "./clock-today";
import type { ShopDatabase } from "./db";
import { ruleInForce, shopToday } from "./rules";
import { CLOCK_OFFSET } from "./sync/meta";
import { useShopDatabase } from "./this-shop";

type Schemas = components["schemas"];

/** The shop's sides, open and closed: a screen shows `is_live` as it needs. */
export function useSides(): Schemas["SideRecord"][] | undefined {
  const db = useShopDatabase();
  return useLiveQuery(async () => db?.side.toArray(), [db]);
}

/** The shop's payment accounts: drawers, mobile money and banks, each with the sides it serves. */
export function usePaymentAccounts():
  Schemas["PaymentAccountRecord"][] | undefined {
  const db = useShopDatabase();
  return useLiveQuery(async () => db?.payment_account.toArray(), [db]);
}

/** The shop's staff on this laptop: active and suspended. Someone who left, or was switched off, was
 * taken off by the pull (SYNC-3), so never shows. */
export function useStaff(): Schemas["StaffRecord"][] | undefined {
  const db = useShopDatabase();
  return useLiveQuery(async () => db?.staff.toArray(), [db]);
}

/**
 * A rule's value in force today, as stored text, for a side or the whole shop (side null): rules.ts says
 * how it is chosen. Its kind (setting_keys) says how to read the text: a screen reads "15" for
 * session.idle_minutes as a whole number. Undefined too for a rule the laptop doesn't know.
 *
 * Today is the shop's day, on the server's clock as far as the laptop knows it (the offset the last
 * pull kept): a laptop whose clock is wrong still turns to a new rule on the right day.
 *
 * The query runs again when the rows change, and once a minute besides, as the clock-in's day turns
 * (clock-today.ts): a laptop left open across midnight with no internet, so with no pull to wake it,
 * still turns to a rule that starts today, within a minute (ATT-2: attendance switched on from the 1st).
 * Each minute, not once at the laptop's own midnight: its clock may run a few minutes ahead of the
 * server's, and the day read on the server's clock would still be yesterday's then.
 *
 * `carried`: the rule as this app knows it, for a laptop that doesn't. A rule's kind and default reach a
 * laptop only with a bootstrap, so a laptop filled before the release that added the rule never learns
 * them, though its pulls still bring the rule's rows (SYNC-13's note): with `carried`, those rows still
 * count, and the default is the app's own (ATT-2). A constant of its module, never an object made at
 * each draw: the query runs again whenever it changes.
 */
export function useRule(
  key: string,
  side: string | null,
  carried?: Schemas["SettingKeyRecord"],
): string | undefined {
  const db = useShopDatabase();
  const timezone = useThisDevice()?.shop.timezone;
  const minute = useMinutes();
  return useLiveQuery(async () => {
    if (db === null || timezone === undefined) return undefined;
    // One read transaction, so the rows, the rule and the offset are seen as they stood together.
    return db.transaction(
      "r",
      [db.setting, db.setting_keys, db.meta],
      async () => {
        // The laptop's own copy first: the server's word for the kind and the default.
        const rule = (await db.setting_keys.get(key)) ?? carried;
        if (rule === undefined) return undefined;
        const rows = await db.setting.where("key").equals(key).toArray();
        return ruleInForce(
          rows,
          rule,
          side,
          shopToday(timezone, await serverNow(db)),
        );
      },
    );
    // `minute` isn't read inside: it is here so the query runs again as it changes.
  }, [db, key, side, timezone, carried, minute]);
}

/**
 * The shop's day today ("2026-12-21"), on the server's clock as far as the laptop knows it, as a rule's day
 * is (useRule): the day a price is read on (priceOn, prices.ts), so the sale screen turns to tomorrow's price
 * at the shop's midnight, offline too, within a minute (SALE-3). Undefined while it is read, or on a laptop
 * not registered.
 */
export function useShopDay(): string | undefined {
  const db = useShopDatabase();
  const timezone = useThisDevice()?.shop.timezone;
  const minute = useMinutes();
  return useLiveQuery(async () => {
    if (db === null || timezone === undefined) return undefined;
    return shopDayNow(db, timezone);
    // `minute` isn't read inside: it is here so the query runs again as it changes.
  }, [db, timezone, minute]);
}

/** The shop's day at this moment, read once: for a screen that acts at a key, as a scan's Enter does, and must not
 * wait for the hook's first read (SALE-3). The same answer as useShopDay's. */
export async function shopDayNow(
  db: ShopDatabase,
  timezone: string,
): Promise<string> {
  return shopToday(timezone, await serverNow(db));
}

/** Now, in milliseconds since 1970, by the laptop's clock put right by the offset the last pull kept. Read
 * inside the caller's query, so a pull that moves the offset runs it again. */
async function serverNow(db: ShopDatabase): Promise<number> {
  const offset = (await db.meta.get(CLOCK_OFFSET))?.value;
  // A note that isn't a real number counts as no offset: the laptop's own clock, the best left.
  return (
    Date.now() +
    (typeof offset === "number" && Number.isFinite(offset) ? offset : 0)
  );
}

/** A count that goes up once a minute, from the first draw: the beat a rule's day turns on. */
function useMinutes(): number {
  const [minute, setMinute] = useState(0);
  useEffect(() => {
    const every = setInterval(
      () => setMinute((count) => count + 1),
      DAY_CHECK_EVERY,
    );
    return () => clearInterval(every);
  }, []);
  return minute;
}
