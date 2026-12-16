// page.tsx — /products/stopped/: Zisizouzwa tena, the products the shop stopped selling, an office screen (CAT-9),
// opened from the link at Bidhaa's foot. The screen itself is features/products/stopped-screen.tsx.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { StoppedScreen } from "@/features/products/stopped-screen";

export default function StoppedProductsPage() {
  return <StoppedScreen />;
}
