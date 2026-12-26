// search-in-address.ts — a list's search: what is typed in its box, what is asked of the server, and the word for it in the
// page's address, /products/?q=kupe, so the back arrow finds the search as it was. Bidhaa's (CAT-3) and Mzigo's (STK-10).
//
// The word is written once the typing pauses, never at every key: a hundred address changes a minute, and Safari refuses
// more than about that many. And at once when the person taps something before the pause is over (settleNow). A tap on a
// product opens its page, which takes a moment, and an address written within that moment makes Next.js throw the opening
// away: the person taps Pumba, and stays on the list. A browser test caught it on a busy laptop (STK-10).
//
// The counter's search (Uza) has no address to keep, and asks the laptop: useSettled alone.
//
// "use client": it keeps state and a timer, in the browser's React.
"use client";

import { useEffect, useEffectEvent, useState } from "react";

import { useWordInAddress } from "./tab-in-address";
import { SETTLE_MS } from "./use-settled";

export interface SearchInAddress {
  /** What the box shows, as typed. */
  typed: string;
  /** The box's onChange. */
  type: (text: string) => void;
  /** What is asked of the server: the address's word, trimmed as it was written, "" for none. */
  asked: string;
  /** Asks and writes what is typed now. For the page's outermost part, as its onClickCapture, which runs before the
   * link's own click: any tap on the page, or Enter on a link. */
  settleNow: () => void;
}

/** `name`: the address's name for the search. `most`: where the box stops, and where a longer word of a pasted address is
 * cut, as the server refuses it. `onNew`: a new search is being written, for a page that must change more of its address in
 * the same go. */
export function useSearchInAddress(
  name: string,
  { most, onNew }: { most: number; onNew?: () => void },
): SearchInAddress {
  const [word, keep] = useWordInAddress(name);
  const asked = (word ?? "").slice(0, most);
  const [typed, type] = useState(asked);
  const wanted = typed.trim();
  const settleNow = () => {
    if (wanted === asked) return;
    keep(wanted === "" ? null : wanted);
    onNew?.();
  };
  // useEffectEvent: the timer calls what this draw holds, without starting over each time the page is drawn again, as when
  // an answer comes while someone types.
  const onPause = useEffectEvent(settleNow);
  useEffect(() => {
    if (wanted === asked) return;
    const timer = window.setTimeout(onPause, SETTLE_MS);
    return () => window.clearTimeout(timer);
  }, [wanted, asked]);
  return { typed, type, asked, settleNow };
}
