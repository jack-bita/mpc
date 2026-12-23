// receipts.ts — how a receipt's number is written (SALE-4, ADR-0007, D7). The count itself is a note of the laptop's
// (LAST_RECEIPT_NUMBER, sync/meta.ts): each sale's save moves it (saveWithReceipt, outbox.ts), and after a wipe the
// bootstrap, and the laptop's own rescue file (rescue.ts, SALE-16), bring it back up.
//
//   V1-0012   side V · laptop 1 · its 12th sale
//
// Made on the laptop, never asked of the server, as the counter sells with no internet. No two laptops can give the same
// one, as the server never gives a laptop's number twice in a shop; and the slip in a customer's hand says which side and
// which laptop to look at. The server reads the count back from this very shape (last_receipt_number,
// backend/apps/sales/selectors.py): change both together.

/** The kind of record that has a receipt, as the server's list of document types names it. Here, not in the sale screen's
 * folder, as the counter's warning reads it too (needs-attention.tsx), on screens that sell nothing. */
export const SALE = "sale";

/** The laptop as its receipts name it: its home side's letter, and its own number in the shop (ThisDevice). */
export interface ReceiptMaker {
  side: string;
  laptop: number;
}

/** The fewest digits of the count: 0012, so a day's slips line up. Past 9999 it grows, never starting again. */
const FEWEST_DIGITS = 4;

/** A receipt's number, its laptop's code and its count caught. At most nine digits of it, as the server reads them (_MOST_DIGITS, beside
 * last_receipt_number): a longer one is damaged, and taken as the count it would make every later receipt that long. */
const PARTS = /^[A-Z](\d+)-(\d{1,9})$/;

/** Which of `laptop`'s sales a receipt's number was: 12 for "V1-0012" and laptop 1; undefined for another laptop's
 * number, and for anything else, as a number read out of a file may be. By the code alone, whatever side's letter stands
 * before it, as the server reads it: a code is never given twice in a shop (D7). */
export function receiptCount(
  number: unknown,
  laptop: number,
): number | undefined {
  const parts = typeof number === "string" ? PARTS.exec(number) : null;
  return parts !== null && parts[1] === String(laptop)
    ? Number(parts[2])
    : undefined;
}

/** The number of the laptop's `count`-th receipt: "V1-0012". */
export function receiptNumber(maker: ReceiptMaker, count: number): string {
  return `${maker.side}${maker.laptop}-${String(count).padStart(FEWEST_DIGITS, "0")}`;
}
