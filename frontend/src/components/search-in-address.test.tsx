// search-in-address.test.tsx — a list's search, typed in its box and kept in the page's address (STK-10): written once the
// typing pauses, or at once when the person taps something first.
//
//     types "k", "ku", "kup", "kupe"             →  /products/?q=kupe, once, 300 ms after the last key
//     types "kupe" and taps a product at once    →  the address says kupe before the tap is acted on, and is not touched after
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSearchInAddress } from "./search-in-address";
import { SETTLE_MS } from "./use-settled";

const onNew = vi.fn();
const onTap = vi.fn();

/** A page as Bidhaa and Mzigo are: a box, and a link that a tap opens. */
function List() {
  const search = useSearchInAddress("q", { most: 10, onNew });
  return (
    <div onClickCapture={search.settleNow}>
      <input
        aria-label="tafuta"
        value={search.typed}
        onChange={(event) => search.type(event.target.value)}
      />
      <p>asked: {search.asked}</p>
      <button type="button" onClick={() => onTap(window.location.search)}>
        Pumba
      </button>
    </div>
  );
}

const type = (text: string) =>
  fireEvent.change(screen.getByLabelText("tafuta"), {
    target: { value: text },
  });
const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));
const address = () => window.location.search;
const asked = () => screen.getByText(/^asked:/).textContent;

beforeEach(() => {
  vi.useFakeTimers();
  onNew.mockClear();
  onTap.mockClear();
  window.history.replaceState(null, "", "/products/");
});

afterEach(() => {
  vi.useRealTimers();
});

describe("a search kept in the address", () => {
  it("is asked and written once the typing pauses, and only its last word", () => {
    render(<List />);
    for (const text of ["k", "ku", "kup", "kupe"]) {
      type(text);
      pass(100);
    }
    expect([address(), asked()]).toEqual(["", "asked: "]);

    pass(SETTLE_MS - 100);

    expect([address(), asked()]).toEqual(["?q=kupe", "asked: kupe"]);
    expect(onNew).toHaveBeenCalledTimes(1);
  });

  it("waits no longer when the page is drawn again meanwhile, as when an answer comes", () => {
    const page = render(<List />);
    type("kupe");
    pass(SETTLE_MS - 50);
    page.rerender(<List />);
    pass(50);

    expect(address()).toBe("?q=kupe");
  });

  it("is written before a tap is acted on, and never after it", () => {
    // Next.js throws away the opening of a page when the address is written while that page is on its way: the person
    // taps Pumba, and stays on the list.
    render(<List />);
    type("pumba ");

    fireEvent.click(screen.getByRole("button", { name: "Pumba" }));

    expect(onTap).toHaveBeenCalledExactlyOnceWith("?q=pumba");
    const written = vi.spyOn(window.history, "replaceState");
    pass(SETTLE_MS * 2);
    expect(written).not.toHaveBeenCalled();
    expect([address(), asked()]).toEqual(["?q=pumba", "asked: pumba"]);
    written.mockRestore();
  });

  it("writes nothing at a tap when nothing new was typed", () => {
    window.history.replaceState(null, "", "/products/?q=kupe");
    render(<List />);
    const written = vi.spyOn(window.history, "replaceState");

    fireEvent.click(screen.getByRole("button", { name: "Pumba" }));

    expect(written).not.toHaveBeenCalled();
    expect(onNew).not.toHaveBeenCalled();
    written.mockRestore();
  });

  it("opens with the address's search, cut where the box stops, and leaves the address when emptied", () => {
    window.history.replaceState(null, "", `/products/?q=${"b".repeat(11)}`);
    render(<List />);
    expect(asked()).toBe(`asked: ${"b".repeat(10)}`);

    type("");
    pass(SETTLE_MS);

    expect([address(), asked()]).toEqual(["", "asked: "]);
  });
});
