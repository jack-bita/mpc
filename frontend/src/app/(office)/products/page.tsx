// page.tsx — /products/: Bidhaa, the shop's products with the server's search, an office screen (CAT-3, 03 §5.10). The
// screen itself is features/products/products-screen.tsx.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { ProductsScreen } from "@/features/products/products-screen";

export default function ProductsPage() {
  return <ProductsScreen />;
}
