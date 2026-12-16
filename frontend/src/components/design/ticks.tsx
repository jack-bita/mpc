// ticks.tsx — tick each of several, with a big row for each: the sides a product is sold on, its Lebo (CAT-4); and a
// lone yes or no, as "Ina bechi na tarehe ya kuisha" (ADR-0039). Choice (choice.tsx) picks one of a few; this piece
// picks any number, none included.
//
// shadcn's checkbox (components/ui/checkbox.tsx) gives the behaviour, through Base UI: Space ticks and unticks, and a
// screen reader says "checkbox, checked". This piece sets the look, as Choice does, and ties a group to its name, hint
// and error:
//   the name names the group     <p id=id-label>               → role="group" aria-labelledby
//   the hint and error explain   <p id=id-hint>, <p id=id-error> → aria-describedby
// A group of checkboxes has no role of its own, as a radiogroup has: "group" with a name is what a screen reader says
// as it enters it ("Inauzwa upande gani?, group").
//
// Each box is a whole row, as tall as a big button (52 px), wrapped in its <label>: a tap anywhere on the row ticks it,
// where shadcn's box alone is 16 px. Its words name the box. Choice's row and dot looks are reused, so a form with both
// reads as one: the same edge, green once ticked, the same 24 px mark, the same ring at full strength.
//
// The screen keeps what is ticked, as a list of the options' values in their order on the screen, as Choice's screen
// keeps its pick: a form sends exactly what it shows.
import { useId } from "react";

import { Checkbox } from "@/components/ui/checkbox";
import { cn } from "@/lib/utils";

import { DOT_LOOK, ROW_LOOK } from "./choice";

/** One box of a group: what the screen gets back when it is ticked, and the words on its row. */
export interface TickOption {
  value: string;
  label: string;
}

/** The box: Choice's mark, square. Its tick drawn at 18 px, not shadcn's 14, to fill the bigger box. */
const BOX_LOOK = cn(DOT_LOOK, "rounded-md [&_svg]:size-4.5");

/** Several boxes under one name: tick any of them. */
export function Ticks({
  label,
  hint,
  error,
  options,
  value,
  onValueChange,
  disabled,
  className,
}: {
  label: string;
  hint?: string;
  error?: string;
  options: TickOption[];
  /** The ticked values; empty for none. */
  value: string[];
  /** Every value ticked after the tap, in the options' order. */
  onValueChange: (value: string[]) => void;
  disabled?: boolean;
  /** Styles the whole group, name to rows, as Field's className does. */
  className?: string;
}) {
  const id = useId();
  const labelId = `${id}-label`;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  // Only the ids that are on the page, as in Field.
  const describedBy =
    [hint ? hintId : null, error ? errorId : null]
      .filter((part) => part !== null)
      .join(" ") || undefined;

  function flip(option: string, ticked: boolean) {
    // Rebuilt from the options, not pushed on the end: the list keeps the screen's order whatever order the taps came.
    onValueChange(
      options
        .map((each) => each.value)
        .filter((each) => (each === option ? ticked : value.includes(each))),
    );
  }

  return (
    <div className={cn("grid gap-2", className)}>
      {/* The Label piece's look, on a <p>, as Choice's: a label names one box, a group is named by aria-labelledby. */}
      <p id={labelId} className="text-base leading-snug font-semibold">
        {label}
      </p>
      {hint ? (
        <p id={hintId} className="text-base text-muted-foreground">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="text-base font-medium text-destructive">
          {error}
        </p>
      ) : null}
      <div
        role="group"
        aria-labelledby={labelId}
        aria-describedby={describedBy}
        className="grid gap-2"
      >
        {options.map((option) => (
          <Tick
            key={option.value}
            label={option.label}
            checked={value.includes(option.value)}
            onCheckedChange={(ticked) => flip(option.value, ticked)}
            disabled={disabled}
            // Each box says the group is wrong, as Field's box does: a screen reader on a box hears it.
            invalid={error !== undefined}
          />
        ))}
      </div>
    </div>
  );
}

/** One box with its own words, for a yes or no: "Ina bechi na tarehe ya kuisha"; and each row of Ticks. */
export function Tick({
  label,
  checked,
  onCheckedChange,
  disabled,
  invalid = false,
  className,
}: {
  label: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  disabled?: boolean;
  /** Its group's error is on show (Ticks). */
  invalid?: boolean;
  className?: string;
}) {
  return (
    <label className={cn(ROW_LOOK, className)}>
      <Checkbox
        checked={checked}
        onCheckedChange={(ticked) => onCheckedChange(ticked)}
        disabled={disabled}
        // undefined, not false, when all is well, as in Field.
        aria-invalid={invalid ? true : undefined}
        className={BOX_LOOK}
      />
      <span>{label}</span>
    </label>
  );
}
