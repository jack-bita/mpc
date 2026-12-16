// page.tsx — /products/new/: Bidhaa mpya, a new product with its vipimo and today's prices, an office screen (CAT-4),
// opened from Ongeza on Bidhaa. The screen itself is features/products/new-product-screen.tsx.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { NewProductScreen } from "@/features/products/new-product-screen";

export default function NewProductPage() {
  return <NewProductScreen />;
}
