// ticks.test.tsx — the ticks piece: any number ticked, a whole row to tap, the list kept in the screen's order, a
// group's name, hint and error tied to it, a lone yes or no, and edges and a focus ring that can be seen (CAT-4,
// ADR-0039).
//
// jsdom paints nothing, so the colours are Choice's, whose sums on the tokens are checked in choice.test.tsx; here, that
// the same classes are on, and the rest by eye on /design.
import { fireEvent, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { render } from "@/test/render";

import { Tick, type TickOption, Ticks } from "./ticks";

const SIDES: TickOption[] = [
  { value: "d", label: "Dawa" },
  { value: "f", label: "Vyakula" },
];

/** A screen in miniature that keeps what is ticked, as a form does. */
function Picker(props: {
  start?: string[];
  hint?: string;
  error?: string;
  disabled?: boolean;
  onPick?: (value: string[]) => void;
}) {
  const [sides, setSides] = useState<string[]>(props.start ?? []);
  return (
    <Ticks
      label="Inauzwa upande gani?"
      options={SIDES}
      value={sides}
      onValueChange={(value) => {
        setSides(value);
        props.onPick?.(value);
      }}
      hint={props.hint}
      error={props.error}
      disabled={props.disabled}
    />
  );
}

const box = (name: string) => screen.getByRole("checkbox", { name });
const ticked = (name: string) => box(name).getAttribute("aria-checked");

describe("the ticks", () => {
  it("is a group named by its label, with a checkbox named by each row's words", () => {
    render(<Picker />);

    expect(
      screen.getByRole("group", { name: "Inauzwa upande gani?" }),
    ).toBeDefined();
    expect(ticked("Dawa")).toBe("false");
    expect(ticked("Vyakula")).toBe("false");
  });

  it("ticks any number, with a tap anywhere on the row", () => {
    const picked = vi.fn();
    render(<Picker onPick={picked} />);

    // The row's words, not the box: the row is the finger's target.
    fireEvent.click(screen.getByText("Vyakula"));
    expect(picked).toHaveBeenLastCalledWith(["f"]);
    fireEvent.click(screen.getByText("Dawa"));
    // Both at once, unlike a choice.
    expect(ticked("Dawa")).toBe("true");
    expect(ticked("Vyakula")).toBe("true");
  });

  it("keeps the screen's order, whatever order the taps came", () => {
    const picked = vi.fn();
    render(<Picker onPick={picked} />);

    fireEvent.click(screen.getByText("Vyakula"));
    fireEvent.click(screen.getByText("Dawa"));

    expect(picked).toHaveBeenLastCalledWith(["d", "f"]);
  });

  it("unticks with a second tap", () => {
    const picked = vi.fn();
    render(<Picker start={["d", "f"]} onPick={picked} />);

    fireEvent.click(screen.getByText("Dawa"));

    expect(picked).toHaveBeenLastCalledWith(["f"]);
    expect(ticked("Dawa")).toBe("false");
  });

  it("ties its hint and its error to the group, and marks each box", () => {
    render(
      <Picker
        hint="Pande ambazo inauzwa"
        error="Chagua angalau upande mmoja."
      />,
    );

    const group = screen.getByRole("group", { name: "Inauzwa upande gani?" });
    const said = group
      .getAttribute("aria-describedby")
      ?.split(" ")
      .map((id) => document.getElementById(id)?.textContent);
    expect(said).toEqual([
      "Pande ambazo inauzwa",
      "Chagua angalau upande mmoja.",
    ]);
    expect(box("Dawa").getAttribute("aria-invalid")).toBe("true");
  });

  it("says nothing extra while all is well", () => {
    render(<Picker />);

    const group = screen.getByRole("group", { name: "Inauzwa upande gani?" });
    expect(group.hasAttribute("aria-describedby")).toBe(false);
    expect(box("Dawa").hasAttribute("aria-invalid")).toBe(false);
  });

  it("does nothing when switched off", () => {
    const picked = vi.fn();
    render(<Picker disabled onPick={picked} />);

    fireEvent.click(screen.getByText("Dawa"));

    expect(picked).not.toHaveBeenCalled();
    expect(ticked("Dawa")).toBe("false");
  });

  it("is as tall as a big button, with a 24 px box, its edges and ring as Choice's", () => {
    render(<Picker />);

    const row = screen
      .getByText("Dawa")
      .closest("label")
      ?.className.split(/\s+/);
    expect(row).toContain("min-h-(--control-big)");
    expect(row).toContain("border-input");
    expect(row).toContain("has-data-checked:border-primary");
    // The box's size and full-strength ring win over shadcn's 16 px and its faded ring: cn() keeps the later one.
    const mark = box("Dawa").className.split(/\s+/);
    expect(mark).toContain("size-6");
    expect(mark).not.toContain("size-4");
    expect(mark).toContain("focus-visible:ring-ring");
    expect(mark).not.toContain("focus-visible:ring-ring/50");
  });
});

describe("a lone tick", () => {
  it("is a checkbox named by its words, a yes or no", () => {
    const changed = vi.fn();
    function Yes() {
      const [on, setOn] = useState(false);
      return (
        <Tick
          label="Ina bechi na tarehe ya kuisha"
          checked={on}
          onCheckedChange={(value) => {
            setOn(value);
            changed(value);
          }}
        />
      );
    }
    render(<Yes />);

    fireEvent.click(screen.getByText("Ina bechi na tarehe ya kuisha"));

    expect(changed).toHaveBeenLastCalledWith(true);
    expect(ticked("Ina bechi na tarehe ya kuisha")).toBe("true");
  });
});
