// address.ts — the page's address as a running app hands it to a screen, for tests (SALE-17). Tests only.
//
// A page reads its address with Next.js's useSearchParams, which says it again each time it changes: by a link, by the
// browser's back, and by the screen's own history.replaceState. Outside a running app it says nothing (null), so a test
// of a screen that moves within its own address reads it from here instead, and hands it over as the page does.
import { useSyncExternalStore } from "react";

/** Tells `onChange` of every move, however it was made, until the screen goes. */
function subscribe(onChange: () => void): () => void {
  const { pushState, replaceState } = window.history;
  // The browser says a move back or forward (popstate), and never a page's own push or replace: Next.js wraps the two
  // to hear them, and so does this.
  window.history.pushState = (...move) => {
    pushState.apply(window.history, move);
    onChange();
  };
  window.history.replaceState = (...move) => {
    replaceState.apply(window.history, move);
    onChange();
  };
  window.addEventListener("popstate", onChange);
  return () => {
    window.history.pushState = pushState;
    window.history.replaceState = replaceState;
    window.removeEventListener("popstate", onChange);
  };
}

/** What the address asks for, and again each time it changes. */
export function useTestAddress(): URLSearchParams {
  const search = useSyncExternalStore(subscribe, () => window.location.search);
  return new URLSearchParams(search);
}
