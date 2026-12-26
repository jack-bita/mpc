// ask-again.ts — an office page left open asks the server again by itself, every minute: Mauzo (SALE-17), Mzigo (STK-10)
// and Hali ya vifaa (SYNC-14). Baba leaves his phone on the table with the day's total on it, and a sale that Asha's
// laptop has just sent must reach it without a tap.
//
// For what the store of server answers holds under one key, all of it at once: useAskAgain, by a press, and
// useAskedEveryMinute, by the clock. And useKeptError, for the reason of a read that never brought anything, which the
// store would take away and bring back at each of those minutes.
//
// Office only, as all of src/api/ is: a counter screen reads the laptop, and never asks (rule 5).
import {
  focusManager,
  type QueryClient,
  type QueryKey,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";

/** How often an open page asks the server again: every minute. A laptop syncs every 30 s (SYNC_EVERY), so a laptop that
 * comes back shows within a minute or so; and a page left open past midnight reads the new day with the syncs made since,
 * not yesterday's answer alone. */
export const ASK_AGAIN_EVERY = 60_000;

/** Asks again for all that is on show of what the store holds under `key`. */
export function useAskAgain(key: QueryKey): () => Promise<void> {
  const store = useQueryClient();
  return () => askAgain(store, key);
}

const askAgain = (store: QueryClient, key: QueryKey) =>
  store.refetchQueries(
    { queryKey: key, type: "active" },
    // One already on its way is left to come: Onyesha zaidi's next sales, too.
    { cancelRefetch: false },
  );

/** Asks for all of it again every minute while it may still change (`live`), and not once it can't, as a day that is
 * over. By one timer for the whole page: TanStack gives each read its own, which starts over at that read's own answer, so
 * they would drift apart, and after a Jaribu tena stay apart (SALE-17's review). As TanStack's, it rests while the page
 * is out of sight, where nobody reads it: the store asks again as the page comes back.
 *
 * `key`: one of the files' own constants, never made at each draw, which would start the minute over. */
export function useAskedEveryMinute(key: QueryKey, live: boolean): void {
  const store = useQueryClient();
  useEffect(() => {
    if (!live) return;
    const timer = setInterval(() => {
      if (focusManager.isFocused()) void askAgain(store, key);
    }, ASK_AGAIN_EVERY);
    return () => clearInterval(timer);
  }, [key, live, store]);
}

/** Why a read failed, kept on show while it is asked again. The store forgets it at once when that read had never
 * brought anything, so each minute the reason would go and come back, and take the keyboard's place with its Jaribu tena
 * (SALE-17's review). Only for the question it failed on (`page`). */
export function useKeptError(
  error: Error | null,
  waiting: boolean,
  page: string | null,
): Error | null {
  const [last, setLast] = useState({ error, page });
  const shown = error ?? (waiting && last.page === page ? last.error : null);
  if (last.error !== shown || last.page !== page)
    setLast({ error: shown, page });
  return shown;
}
