// search-key.ts — `/` puts the keyboard in a page's search box, on a laptop (CAT-3; keyboard first, 03 §14), as it does
// on GitHub, Gmail and YouTube: Meneja presses `/` and types "kupe", with no mouse. It owns that one key, so every page
// with a search box gives it the same way.
//
// "use client": it listens to the keyboard, in the browser.
"use client";

import { type RefObject, useEffect } from "react";

/** While the page that calls it is on the screen, `/` moves the keyboard to the box `search` points at, with its text
 * chosen, so the next key replaces it. Left alone: a `/` typed into any box (a form's "1/2"), one pressed inside an
 * open sheet, which keeps the keyboard until it closes, and Ctrl, ⌘ or Alt with `/`, the browser's and a screen
 * reader's own keys. */
export function useSlashToSearch(
  search: RefObject<HTMLInputElement | null>,
): void {
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey)
        return;
      const box = search.current;
      if (box === null) return;
      const at = event.target;
      if (
        at instanceof Element &&
        at.closest(
          'input, textarea, select, [contenteditable="true"], [role="dialog"]',
        )
      )
        return;
      // The key's own work is to type a "/": taken away, or the box would get one the moment it has the keyboard.
      event.preventDefault();
      box.focus();
      box.select();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [search]);
}
