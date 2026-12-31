// drawer.ts — this side's cash drawer today, as the laptop knows it (CASH-1, 02 §10): whether its day is open, and
// with how much, by whom and when; and opening it, offline too. It owns what a drawer opening's payload holds on the
// laptop.
//
// Open is known from two places, the server's word first:
//   the list of open days    `drawer_session`, brought by the sync: an opening typed on the side's other laptop too
//   this laptop's opening    its own document of today, sent or not: with no internet the drawer is open the moment
//                            it is typed, and it stays so between the push and the pull that brings the server's row
//
// The server's first, as two laptops with no internet may both open one drawer: the first to reach the server counts,
// and a manager looks at the two (drawer_conflict). An opening the server refused opened nothing, so it doesn't count:
// the counter's warning names it (needs-attention.tsx), and the drawer asks to be opened again.
//
// Today is the shop's date by the laptop's own clock (useClockDay), as its taps' is, never the clock put right by the
// server's offset (useShopDay). The opening carries the laptop's time and the server takes its day from that; a sale's
// too. With two clocks, a laptop a day behind would open one day and then ask for another, for ever.
import { useLiveQuery } from "dexie-react-hooks";

import { useThisDevice } from "@/features/devices/this-device";

import { dayWindow, useClockDay } from "./clock-today";
import type { PaymentAccountRow, ShopDatabase } from "./db";
import { saveDocument } from "./outbox";
import { shopToday } from "./rules";
import { useShopDatabase } from "./this-shop";

/** A drawer opening's type, as the server names it (apps/sync/document_types.py). */
export const DRAWER_OPENING = "drawer_opening";
/** Its payload's shape version: DrawerOpeningShape, apps/money/documents.py. */
const VERSION = 1;

/** A drawer opening's payload: which drawer, and the cash counted in it, as text (rule 3): "20000". Who and when are
 * the envelope's, as every document's. */
export type DrawerOpeningPayload = { account: string; opening_cash: string };

/** The morning's count, as a screen shows it. */
export interface Opening {
  /** Whole shillings as text: "20000" as typed here, "20000.00" as the server sends it. */
  cash: string;
  /** Who counted it: a staff id. */
  by: string;
  /** When, by the clock of the laptop it was typed on, with its zone (`Z`). */
  at: string;
}

/** This side's drawer today. `noDrawer`: the laptop holds no cash drawer for its side, a shop not set up yet. */
export type DrawerToday =
  | { state: "noDrawer" }
  | { state: "closed"; account: string }
  | { state: "open"; account: string; opening: Opening };

/** The cash drawer that takes `side`'s money, or null where the laptop holds none: the server refuses cash put
 * anywhere else (payment.not_cash_drawer, payment.account_not_for_side). */
export function drawerOf(
  accounts: readonly PaymentAccountRow[],
  side: string,
): string | null {
  return (
    accounts.find(
      (account) =>
        account.kind === "cash_drawer" && account.sides.includes(side),
    )?.id ?? null
  );
}

/** Cash formatMoney can write: whole shillings, "20000" or "20000.00", at most the twelve digits a money column holds. */
const WHOLE_SHILLINGS = /^[0-9]{1,12}(\.0{1,2})?$/;

/** The drawer and the cash of an opening's payload; null for a damaged one (a bug's, or a rescue file's), as
 * formatMoney throws on an amount it can't write, and would take the whole screen with it. */
export function openingIn(
  payload: unknown,
): { account: string; cash: string } | null {
  const { account, opening_cash } = (payload ?? {}) as {
    account?: unknown;
    opening_cash?: unknown;
  };
  return typeof account === "string" &&
    typeof opening_cash === "string" &&
    WHOLE_SHILLINGS.test(opening_cash)
    ? { account, cash: opening_cash }
    : null;
}

/** The opening of `account`'s day, or undefined while nobody opened it. The server's row first, by itself: on most reads
 * it is the whole answer, and the laptop's own documents are then never asked for. A read of them waits behind any save
 * under way in another tab, and the sale screen shows nothing until the drawer is known. */
async function openingOn(
  db: ShopDatabase,
  timezone: string,
  account: string,
  day: string,
): Promise<Opening | undefined> {
  const kept = await db.drawer_session
    .where("[account+business_date]")
    .equals([account, day])
    .first();
  return kept === undefined
    ? openedHere(db, timezone, account, day)
    : { cash: kept.opening_cash, by: kept.opened_by, at: kept.opened_at };
}

/** This laptop's own opening of `account`'s day, sent or not, but one the server refused. */
async function openedHere(
  db: ShopDatabase,
  timezone: string,
  account: string,
  day: string,
): Promise<Opening | undefined> {
  const [from, to] = dayWindow(day);
  // One read transaction, so the openings, their outbox rows and their sent copies are seen as they stood together,
  // never one that has left the outbox and not reached the sent ones.
  const { documents, waiting, sent } = await db.transaction(
    "r",
    [db.documents, db.outbox, db.sent_archive],
    async () => {
      const documents = await db.documents
        .where("[type+client_time]")
        .between([DRAWER_OPENING, from], [DRAWER_OPENING, to], true, true)
        .toArray();
      const ids = documents.map((each) => each.id);
      return {
        documents,
        waiting: await db.outbox.bulkGet(ids),
        sent: await db.sent_archive.bulkGet(ids),
      };
    },
  );
  // The first by number, were there ever two: the server keeps the first that reaches it, and they leave in that order.
  // Never by time, as a clock set back would turn them round.
  const [first] = documents
    .flatMap((document, at) => {
      const opening = openingIn(document.payload);
      if (
        opening === null ||
        opening.account !== account ||
        waiting[at]?.status === "needs_attention" ||
        shopToday(timezone, Date.parse(document.client_time)) !== day
      )
        return [];
      const seq =
        waiting[at]?.device_seq ??
        sent[at]?.device_seq ??
        Number.POSITIVE_INFINITY;
      return [
        {
          seq,
          opening: {
            cash: opening.cash,
            by: document.created_by,
            at: document.client_time,
          },
        },
      ];
    })
    .sort((one, other) => one.seq - other.seq);
  return first?.opening;
}

/** This side's drawer today, read live: an opening typed here, or brought by a sync, shows at once, and at the shop's
 * midnight it is closed again by itself. Undefined while the first read runs, or on a laptop with no shop. */
export function useDrawerToday(): DrawerToday | undefined {
  const db = useShopDatabase();
  const device = useThisDevice();
  const side = device?.homeSide.id;
  const timezone = device?.shop.timezone;
  const day = useClockDay();
  return useLiveQuery(async (): Promise<DrawerToday | undefined> => {
    if (db === null || side === undefined || timezone === undefined)
      return undefined;
    // The day of this very read: `day` only turns within the minute, and an opening saved in the first seconds after
    // midnight must be read as today's at once.
    const today = shopToday(timezone, Date.now());
    const account = drawerOf(await db.payment_account.toArray(), side);
    if (account === null) return { state: "noDrawer" };
    const opening = await openingOn(db, timezone, account, today);
    return opening === undefined
      ? { state: "closed", account }
      : { state: "open", account, opening };
    // `day` isn't read inside: it is here so the query runs again as the day turns.
  }, [db, side, timezone, day]);
}

/**
 * Opens the day of `account`, the side's drawer, with the `cash` counted in it, in `by`'s name; gives the opening that
 * counts. Saved on the laptop as one document, so it holds with no internet; the sync sends it later, by itself. Throws
 * what saveDocument throws: NeverFilled on a laptop with no first sync, or the database's own refusal.
 *
 * Looked at once more just before the save: a sync may have brought the other laptop's opening while she was typing. A
 * second one would change nothing, and would send a manager to look at a drawer_conflict the laptop could see coming. Two
 * openings in the same moment can still both be saved: the server keeps the first, and flags the other.
 */
export async function openDrawer(
  db: ShopDatabase,
  timezone: string,
  { account, cash, by }: { account: string; cash: string; by: string },
): Promise<Opening> {
  // The day of this moment, as the server will read it from the document: a sheet left open past midnight opens the new
  // day's drawer.
  const day = shopToday(timezone, Date.now());
  const already = await openingOn(db, timezone, account, day);
  if (already !== undefined) return already;
  const payload: DrawerOpeningPayload = { account, opening_cash: cash };
  const saved = await saveDocument(db, {
    type: DRAWER_OPENING,
    schema_version: VERSION,
    created_by: by,
    payload,
  });
  return { cash, by, at: saved.client_time };
}
