// search-key.test.tsx — `/` puts the keyboard in a page's search box, on a laptop (CAT-3; keyboard first, 03 §14), as
// it does on GitHub or Gmail: Meneja at the office laptop presses `/` and types "kupe", with no mouse.
//
//     `/` anywhere on the page           → the search box, its text chosen, no "/" typed into it
//     `/` while typing in a box          → a "/", as typed: "1/2" in a form stays "1/2"
//     `/` inside an open sheet           → nothing: the sheet keeps the keyboard (Base UI's dialog)
//     Ctrl+/ or ⌘/                       → nothing: the browser's or a screen reader's own keys
import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { describe, expect, it } from "vitest";

import { useSlashToSearch } from "./search-key";

function Page({ withSearch = true }: { withSearch?: boolean }) {
  const box = useRef<HTMLInputElement>(null);
  useSlashToSearch(box);
  return (
    <div>
      {withSearch && (
        <input aria-label="search" ref={box} defaultValue="pumba" />
      )}
      <input aria-label="note" />
      <button type="button">Chuja</button>
      <div role="dialog">
        <button type="button">Ghairi</button>
      </div>
    </div>
  );
}

function press(on: Element, init: KeyboardEventInit = {}): boolean {
  // fireEvent answers false when the page took the key's default away (preventDefault).
  return fireEvent.keyDown(on, { key: "/", ...init });
}

describe("useSlashToSearch", () => {
  it("puts the keyboard in the search box, with its text chosen", () => {
    render(<Page />);
    const typedIntoTheBox = press(
      screen.getByRole("button", { name: "Chuja" }),
    );

    const box = screen.getByRole<HTMLInputElement>("textbox", {
      name: "search",
    });
    expect(document.activeElement).toBe(box);
    // Chosen, so the next key replaces "pumba" at once; and the "/" itself never reaches the box.
    expect([box.selectionStart, box.selectionEnd]).toEqual([0, "pumba".length]);
    expect(typedIntoTheBox).toBe(false);
  });

  it("works from the page itself, nothing focused", () => {
    render(<Page />);
    press(document.body);
    expect(document.activeElement).toBe(
      screen.getByRole("textbox", { name: "search" }),
    );
  });

  it("leaves a / typed into a box as it is", () => {
    render(<Page />);
    const note = screen.getByRole("textbox", { name: "note" });
    note.focus();
    expect(press(note)).toBe(true);
    expect(document.activeElement).toBe(note);
  });

  it("leaves the keyboard inside an open sheet", () => {
    render(<Page />);
    const cancel = screen.getByRole("button", { name: "Ghairi" });
    cancel.focus();
    expect(press(cancel)).toBe(true);
    expect(document.activeElement).toBe(cancel);
  });

  it.each([{ ctrlKey: true }, { metaKey: true }, { altKey: true }])(
    "leaves the key alone with %o",
    (held) => {
      render(<Page />);
      const button = screen.getByRole("button", { name: "Chuja" });
      button.focus();
      expect(press(button, held)).toBe(true);
      expect(document.activeElement).toBe(button);
    },
  );

  it("does nothing on a page with no search box drawn yet", () => {
    render(<Page withSearch={false} />);
    expect(press(document.body)).toBe(true);
  });

  it("stops listening when the page goes", () => {
    const { unmount } = render(<Page />);
    unmount();
    expect(press(document.body)).toBe(true);
  });
});
