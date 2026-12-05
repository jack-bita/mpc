// use-settled.ts — a value that follows another once it has stopped changing for a moment: what was typed in a search
// box, once the typing pauses (CAT-3). It owns that wait, so a screen that asks the server as someone types asks once
// a pause, never once a key: "kupe" typed in four keys is one question, about "kupe", not four.
//
// Why not React's own useDeferredValue: it only lets React draw the new value later, when it has time; it never waits
// for the typing to stop, so each key would still reach the server.
//
// "use client": it keeps state and a timer, in the browser's React.
"use client";

import { useEffect, useState } from "react";

/** How long the typing must pause before a search box's text is asked about: longer than the gap between two keys
 * of someone typing a word, shorter than they notice. */
export const SETTLE_MS = 300;

/** `value`, once it has stayed the same for `wait` milliseconds; the first value at once, so a page opened with a
 * search in its address asks about it straight away. */
export function useSettled<T>(value: T, wait: number = SETTLE_MS): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    // Each new value starts the wait again; the one before it is dropped (the cleanup), so only the last is kept.
    const timer = window.setTimeout(() => setSettled(value), wait);
    return () => window.clearTimeout(timer);
  }, [value, wait]);
  return settled;
}
