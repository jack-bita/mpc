// page.tsx — /stock/: Mzigo, what is left of each product on a side, an office screen (STK-10, 03 §5.15). The screen
// itself is features/stock/stock-screen.tsx.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { StockScreen } from "@/features/stock/stock-screen";

export default function StockPage() {
  return <StockScreen />;
}
