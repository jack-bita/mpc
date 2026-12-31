// page.tsx — /drawer/, the Droo page, in the counter area (CASH-1): the side's cash drawer opened each morning at a
// shop laptop, offline too. The screen itself is drawer.tsx; the counter's frame around it names who is here and sends
// anyone else to the name tiles (counter-frame.tsx).
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { DrawerScreen } from "./drawer";

export default function DrawerPage() {
  return <DrawerScreen />;
}
