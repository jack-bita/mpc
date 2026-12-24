// page.tsx — /stock/view/?id=…: what is left of one product, side by side, with its lots, an office screen (STK-10). The
// screen itself is features/stock/product-stock-page.tsx; this page only reads the product's id from the address.
//
// A query string, not a [id] page: the app is plain files built ahead of time (ADR-0016), and a product added today has no
// file of its own. useSearchParams reads it, inside Suspense: the build makes this page with no address, and Next.js
// needs the boundary to leave the part that reads one to the browser.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { ProductStockScreen } from "@/features/stock/product-stock-page";
import { STOCK_PRODUCT_PARAM } from "@/features/stock/stock";

export default function ProductStockPage() {
  return (
    <Suspense>
      <StockFromTheAddress />
    </Suspense>
  );
}

function StockFromTheAddress() {
  // Null outside a running Next.js app, though its type says otherwise: a test renders the page with no router, as
  // the every-page-in-English test does (language.test.tsx).
  const address: URLSearchParams | null = useSearchParams();
  // An address with no id, or an empty one, names no product: the screen says so, and asks nothing.
  return <ProductStockScreen id={address?.get(STOCK_PRODUCT_PARAM) || null} />;
}
