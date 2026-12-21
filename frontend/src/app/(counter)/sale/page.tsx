// page.tsx — /sale/, the Uza screen, in the counter area (SALE-3): a sale at a shop laptop, from the search
// to the cash, offline. The screen itself is sale.tsx; the counter's frame around it names who is here and
// sends anyone else to the name tiles (counter-frame.tsx).
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { SaleScreen } from "./sale";

export default function SalePage() {
  return <SaleScreen />;
}
