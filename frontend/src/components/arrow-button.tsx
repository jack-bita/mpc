// arrow-button.tsx — ‹ or ›, a square button as tall as a normal one, that moves a page to what comes before or after:
// Mauzo's days, months and years (SALE-17), and Mzigo's pages of products (STK-10). Named by a word, as a screen reader
// can't read an arrow.
//
// At the end it can't pass, it is greyed out and never taken away: pressed to get there, a button that went would take the
// keyboard's place with it, back to the page's top. focusableWhenDisabled keeps it in the Tab order, said "dimmed" by a
// screen reader (the months' own switch, features/attendance/month-switch.tsx, works the same way).
import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/design/button";

export function ArrowButton({
  to,
  name,
  disabled = false,
  onPress,
}: {
  to: "before" | "after";
  /** What it does, in words: "Siku iliyotangulia". */
  name: string;
  disabled?: boolean;
  onPress: () => void;
}) {
  const Chevron = to === "before" ? ChevronLeft : ChevronRight;
  return (
    <Button
      kind="second"
      size="normal"
      aria-label={name}
      className="w-(--control-normal) px-0"
      disabled={disabled}
      focusableWhenDisabled
      onClick={onPress}
    >
      <Chevron aria-hidden className="size-6" />
    </Button>
  );
}
