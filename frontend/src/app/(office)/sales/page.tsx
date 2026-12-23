// page.tsx — /sales/: Mauzo, what the shop sold, an office screen (SALE-17). The counter's own screen, which sells, is
// /sale/. The screen itself is features/sales/sales-screen.tsx.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { SalesScreen } from "@/features/sales/sales-screen";

export default function SalesPage() {
  return <SalesScreen />;
}
