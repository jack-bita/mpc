// page.tsx — /stock/expiring/: the lots that expire soon, the nearest date on top, an office screen opened from Mzigo
// (STK-11, 03 §5.15). The screen itself is features/stock/expiring-page.tsx.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { ExpiringScreen } from "@/features/stock/expiring-page";

export default function ExpiringPage() {
  return <ExpiringScreen />;
}
