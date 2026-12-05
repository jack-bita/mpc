// use-settled.test.ts — a value that follows another once it stops changing for a moment (CAT-3): what Meneja types in
// Bidhaa's search box reaches the server once he pauses, never at every key.
//
//     types "k", "ku", "kup", "kupe", 100 ms apart   →  settles on "kupe" alone, 300 ms after the last key
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SETTLE_MS, useSettled } from "./use-settled";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useSettled", () => {
  it("starts with the first value at once", () => {
    // A page opened with ?q=kupe asks about "kupe" straight away, with no wait.
    const { result } = renderHook(() => useSettled("kupe"));
    expect(result.current).toBe("kupe");
  });

  it("follows a new value once it has stayed for the wait", () => {
    const { result, rerender } = renderHook(({ typed }) => useSettled(typed), {
      initialProps: { typed: "" },
    });
    rerender({ typed: "kupe" });
    act(() => vi.advanceTimersByTime(SETTLE_MS - 1));
    expect(result.current).toBe("");
    act(() => vi.advanceTimersByTime(1));
    expect(result.current).toBe("kupe");
  });

  it("waits again at each change, and keeps only the last", () => {
    // Four keys 100 ms apart: none of the first three ever settles, so the server is asked once, about "kupe".
    const { result, rerender } = renderHook(({ typed }) => useSettled(typed), {
      initialProps: { typed: "" },
    });
    const seen: string[] = [];
    for (const typed of ["k", "ku", "kup", "kupe"]) {
      rerender({ typed });
      act(() => vi.advanceTimersByTime(100));
      seen.push(result.current);
    }
    expect(seen).toEqual(["", "", "", ""]);
    act(() => vi.advanceTimersByTime(SETTLE_MS));
    expect(result.current).toBe("kupe");
  });

  it("waits as long as it is told", () => {
    const { result, rerender } = renderHook(
      ({ typed }) => useSettled(typed, 50),
      { initialProps: { typed: "" } },
    );
    rerender({ typed: "bran" });
    act(() => vi.advanceTimersByTime(50));
    expect(result.current).toBe("bran");
  });
});
