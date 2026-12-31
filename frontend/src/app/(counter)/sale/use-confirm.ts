// use-confirm.ts — *Thibitisha*'s work on the Uza screen (SALE-4, 03 §6.2): what holds the sale now, and saving it, once,
// on this laptop. confirm.ts says what holds it and writes the document; saveWithReceipt (offline/outbox.ts) saves it in
// one transaction, gives it its receipt number, and wakes the sync. The screen (sale.tsx) shows what comes back.
//
// It reads and writes the laptop alone, so a sale is saved the same with no internet (rule 5, ADR-0019).
//
// "use client": it reads the laptop's database, in the browser.
"use client";

import type { Big } from "big.js";
import { useCallback, useRef, useState } from "react";

import { useThisDevice } from "@/features/devices/this-device";
import { usePersonAtCounter } from "@/features/login/at-the-counter";
import { drawerOf } from "@/offline/drawer";
import { NeverFilled, saveWithReceipt } from "@/offline/outbox";
import { usePaymentAccounts } from "@/offline/reference";
import { useShopDatabase } from "@/offline/this-shop";

import { cashBack } from "./cash";
import { type Held, saleDocument, whyHeld } from "./confirm";
import type { SaleLine } from "./lines";
import type { LineStocks } from "./stock-warning";

/** A sale just kept, as the green line tells it. */
export interface KeptSale {
  /** The number on its receipt: "V1-0012". */
  number: string;
  total: Big;
  /** The change to give back; undefined where no cash was typed, the exact amount. */
  change: Big | undefined;
}

/** Why a save failed: the laptop has had no first sync yet, so it can't number a sale; or anything else, a full disk. */
export type SaveProblem = "firstSync" | "failed";

export function useConfirm({
  lines,
  step,
  total,
  given,
  stocks,
  blocked,
}: {
  lines: readonly SaleLine[];
  /** The shop's rounding step; undefined while it is read, when there is no total either. */
  step: Big | undefined;
  total: Big | undefined;
  given: string;
  stocks: LineStocks | undefined;
  blocked: boolean;
}) {
  const db = useShopDatabase();
  const device = useThisDevice();
  const person = usePersonAtCounter();
  const accounts = usePaymentAccounts();
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<SaveProblem | null>(null);
  // Beside the state: two taps quicker than a draw both see `saving` as it was, and would sell the bag twice.
  const running = useRef(false);

  const side = device?.homeSide.id;
  const drawer =
    accounts === undefined || side === undefined
      ? undefined
      : drawerOf(accounts, side);
  const held: Held | undefined = whyHeld({
    lines,
    total,
    given,
    stocks,
    blocked,
    drawer,
  });

  /** Saves the sale, and gives what the green line says; undefined where nothing was saved: held, already on its way,
   * or failed (`problem`). */
  async function confirm(): Promise<KeptSale | undefined> {
    if (running.current || held !== undefined) return undefined;
    // Never missing where nothing holds the sale and someone is at the counter; asked for the type checker.
    if (!db || !device || !person || !step || !total || !drawer)
      return undefined;
    running.current = true;
    setSaving(true);
    setProblem(null);
    try {
      const { draft, effects } = saleDocument({
        lines,
        step,
        drawer,
        seller: person.row.id,
        side: device.homeSide.id,
      });
      const { number } = await saveWithReceipt(
        db,
        draft,
        { side: device.homeSide.code, laptop: device.code },
        effects,
      );
      const back = cashBack(given, total);
      return {
        number,
        total,
        change: back?.kind === "change" ? back.amount : undefined,
      };
    } catch (error) {
      if (error instanceof NeverFilled) setProblem("firstSync");
      else {
        // A bug in this screen, or a database that refused: a full disk, a browser that blocks storage. Nothing of the
        // sale was kept, so the seller must know before the customer leaves.
        console.error("a sale was not saved", error);
        setProblem("failed");
      }
      return undefined;
    } finally {
      running.current = false;
      setSaving(false);
    }
  }

  /** Whether a save is on its way this very moment: the lines are not to change under it. */
  const isSaving = useCallback(() => running.current, []);
  /** The seller changed the sale since a save failed: what was said about it goes. */
  const forgetProblem = useCallback(() => setProblem(null), []);

  return { held, saving, problem, confirm, isSaving, forgetProblem };
}
