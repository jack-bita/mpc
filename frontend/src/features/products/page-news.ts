// page-news.ts — the one line Bidhaa mpya leaves for the product's page it lands on (CAT-4): "Pumba ya mahindi
// imeongezwa." The workers' forms do the same for a worker's page (features/workers/page-news.ts, UI-11), and this is
// that idea for a product: a long form is a page of its own, so the line that says what it did is written on one page
// and shown on the next. And for Bidhaa itself (CAT-11's review, Jack: B): a side's Ondoa that takes a product off the
// last side the person sees leaves them nothing to come back to, so the Sheet sends them to Bidhaa, with its line.
//
// Kept in the tab's memory, a value in this file: moving between the app's pages keeps the app loaded, so the note
// survives the move; a refresh loads the app afresh, so the line never shows a second time. Nothing of it reaches the
// server. Read as the product's page draws, forgotten once it is on the screen, whoever it names, as the workers' is:
// React may draw a page more than once before it shows, so the read and the forgetting are two steps.

/** The line, and the product whose page shows it; null for Bidhaa, the list. */
export type ProductNews = { product: string | null; sentence: string };

/** The note waiting for the next product's page; null when none waits. */
let waiting: ProductNews | null = null;

/** Bidhaa mpya and Badilisha, as each moves to the product's page, or a side's Ondoa to Bidhaa: the line to show there.
 * A second note replaces the first. */
export function leaveNews(news: ProductNews): void {
  waiting = news;
}

/** The page, as it draws: the note left, if any, still kept; each page shows only one that names it. */
export function peekNews(): ProductNews | null {
  return waiting;
}

/** The page, once it is on the screen: the note is spent. */
export function forgetNews(): void {
  waiting = null;
}
