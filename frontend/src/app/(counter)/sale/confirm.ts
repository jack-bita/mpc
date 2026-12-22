// confirm.ts — a sale's lines as the document the server keeps, and what holds *Thibitisha* (SALE-4, 02 §9, 03 §6.2).
// Pure: no database, no clock, so each rule is a plain test. The screen (sale.tsx) reads the laptop's rows, asks here,
// and hands the answer to saveWithReceipt (offline/outbox.ts), which saves it all in one transaction.
//
//   Pumba · Mfuko 50 kg   1 × 65,000   → a line of the document   and 50 kg off Dawa's shelf
//   Pumba · Kilo          2 ×  1,400   → a line of the document   and  2 kg off Dawa's shelf
//   Jumla 67,800, given 70,000         → cash 67,800 into Droo ya Dawa; the change, 2,200, is never sent
//
// It is the laptop's half of the sale document, version 1; the server's is SaleShape in
// backend/apps/sales/documents.py (rule 6). A box added on one side alone is a new version of the document.
import type { Big } from "big.js";

import { Decimal, moneyText, quantityText } from "@/lib/decimal";
import { newId } from "@/lib/ids";
import { lineSums, saleTotals } from "@/lib/sale";
import type { PaymentAccountRow } from "@/offline/db";
import type { Draft, EffectDraft } from "@/offline/outbox";
import { SALE } from "@/offline/receipts";

import { cashBack } from "./cash";
import { type SaleLine, wholeQuantity } from "./lines";
import { type LineStocks, overStock } from "./stock-warning";

/** The version of the sale's shape, as the server's list of document types holds it (apps/sync/document_types.py). */
const VERSION = 1;

/** A confirmed sale, for saveWithReceipt: the document, and the stock its lines take. */
export interface ConfirmedSale {
  draft: Draft;
  effects: EffectDraft[];
}

/**
 * The document of a sale of `lines`, paid in cash into `drawer`, sold by `seller` on `side`; its receipt number is the
 * save's to add. Made only once nothing holds *Thibitisha* (whyHeld): a line with no number here is a bug, so it
 * throws, as SALE-1's sums do, and nothing is saved.
 */
export function saleDocument({
  lines,
  step,
  drawer,
  seller,
  side,
}: {
  lines: readonly SaleLine[];
  /** The shop's rounding step, copied onto the sale, so a later change of the rule never changes it (T4). */
  step: Big;
  drawer: string;
  seller: string;
  side: string;
}): ConfirmedSale {
  const worked = lines.map((line) => {
    const quantity = wholeQuantity(line.quantity);
    if (quantity === undefined)
      throw new RangeError(`"${line.quantity}" is no quantity to sell.`);
    const list = new Decimal(line.price.retail);
    // At the list price, as no price is bargained before SALE-5: the same sums *Mauzo haya* shows (workOut).
    return { line, quantity, list, sums: lineSums(quantity, list, list, step) };
  });
  const { total } = saleTotals(
    worked.map(({ sums }) => sums),
    new Decimal("0"),
  );

  return {
    draft: {
      type: SALE,
      schema_version: VERSION,
      created_by: seller,
      // Every amount as text, as its column holds it (rule 3).
      payload: {
        rounding_step: moneyText(step),
        // The lines' own totals added up: the server refuses a sale whose total says otherwise (sale.total_not_lines).
        total: moneyText(total),
        lines: worked.map(({ line, quantity, list, sums }) => ({
          // The line's own id, so a return made on this laptop can name it (03 §6.2).
          id: line.id,
          product: line.product.id,
          selling_unit: line.unit.id,
          quantity: quantityText(quantity),
          // The three prices from the price row the customer heard, never the newest one (lines.ts).
          list_price: moneyText(list),
          // Null: no bargaining on it (02 §9).
          floor_price:
            line.price.floor === null
              ? null
              : moneyText(new Decimal(line.price.floor)),
          unit_price: moneyText(list),
          line_total: moneyText(sums.lineTotal),
          // No lot: a medicine with lots is held until SALE-8.
          batch: null,
        })),
        cash: {
          payment_id: newId(),
          account: drawer,
          // What the sale costs, never what was handed over: the change went back to the customer (SALE-1).
          amount: moneyText(total),
        },
      },
    },
    // One per line, in the base unit, below 0 as the goods leave: the stock on screen drops at once (03 §6.1).
    effects: worked.map(({ line, quantity }) => ({
      product: line.product.id,
      side,
      quantity: quantityText(
        quantity.times(new Decimal(line.unit.factor)).times("-1"),
      ),
    })),
  };
}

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

/** Why *Thibitisha* won't save yet. `reading`: the laptop's own rows are still on their way, for a moment, so there
 * is nothing to tell the seller. `product`: the name of the first product the reason is about. */
export type Held =
  | { kind: "reading" | "noTotal" | "noDrawer" }
  | { kind: "cashShort" | "cashTooMuch" | "cashInvalid" }
  | { kind: "lots" | "gone" | "overStock"; product: string };

/** What the screen knows of the sale as the seller confirms it. */
export interface Checked {
  lines: readonly SaleLine[];
  /** The *Jumla*, undefined while a line has no number or the shop's step isn't known (workOut). */
  total: Big | undefined;
  /** The cash, as typed. */
  given: string;
  /** Each product's stock here; undefined, or without the product just added, while it is read. */
  stocks: LineStocks | undefined;
  /** Whether this side blocks selling past its shelf (`stock.block_negative`). */
  blocked: boolean;
  /** This side's cash drawer; null for none, undefined while it is read. */
  drawer: string | null | undefined;
}

/**
 * What holds the sale, or undefined when it may be saved. One reason at a time, the goods before the money: a seller
 * fixes the lines first, as a line taken off changes what the cash must cover.
 */
export function whyHeld({
  lines,
  total,
  given,
  stocks,
  blocked,
  drawer,
}: Checked): Held | undefined {
  // Nothing sold, or nothing to pay (a cheap line rounded down to 0 by a big step): the server keeps neither.
  if (lines.length === 0 || total === undefined || total.lte("0"))
    return { kind: "noTotal" };

  // A medicine must say which lot it came from (S3), and picking the lot is SALE-8's. The server refuses a line of one
  // with no lot, after the customer has left with it: so held here (Jack, SALE-4: A).
  // By the laptop's row now, not only the line's own copy: a pull may bring the switch while the line is on the sale.
  const withLots = lines.find(
    (line) =>
      line.product.tracks_batches ||
      stocks?.get(line.product.id)?.tracksBatches === true,
  );
  if (withLots !== undefined)
    return { kind: "lots", product: withLots.product.name };

  // Only where Baba switched the block on: by default the stock warns and never stops a real sale (ADR-0010).
  if (blocked) {
    // Every product's own count, or the block would let through what it knows nothing of (SALE-4's review): a moment's
    // wait for one just added; and one gone from the laptop, archived by a pull mid-sale, has no count to sell by.
    if (
      stocks === undefined ||
      lines.some((line) => !stocks.has(line.product.id))
    )
      return { kind: "reading" };
    const gone = lines.find((line) => stocks.get(line.product.id) === null);
    if (gone !== undefined) return { kind: "gone", product: gone.product.name };
    const over = overStock(lines, stocks);
    const tooMuch = lines.find((line) => over.has(line.product.id));
    if (tooMuch !== undefined)
      return { kind: "overStock", product: tooMuch.product.name };
  }

  if (drawer === undefined) return { kind: "reading" };
  if (drawer === null) return { kind: "noDrawer" };

  // An empty box is the exact amount (the card's default): most customers count it out, and typing it again would
  // cost the seller a step at every sale.
  const back = cashBack(given, total);
  if (back?.kind === "short") return { kind: "cashShort" };
  if (back?.kind === "tooMuch") return { kind: "cashTooMuch" };
  if (back?.kind === "invalid") return { kind: "cashInvalid" };
  return undefined;
}
