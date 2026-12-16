// page.tsx — /products/edit/?id=…: Badilisha, a product's fields and Lebo on a page of its own, an office screen
// (CAT-9), opened from Badilisha on the product's page. The screen itself is features/products/edit-product-screen.tsx;
// this page only reads the id from the address.
//
// A query string, not a [id] page: the app is plain files built ahead of time (ADR-0016). useSearchParams reads it,
// inside Suspense, as the build makes this page with no address.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { EditProductScreen } from "@/features/products/edit-product-screen";
import { PRODUCT_PARAM } from "@/features/products/products";

export default function EditProductPage() {
  return (
    <Suspense>
      <ProductFromTheAddress />
    </Suspense>
  );
}

function ProductFromTheAddress() {
  // Null outside a running Next.js app, though its type says otherwise: a test renders the page with no router, as
  // the every-page-in-English test does (language.test.tsx).
  const address: URLSearchParams | null = useSearchParams();
  // An address with no id, or an empty one, names none: the screen says so, and asks nothing.
  return <EditProductScreen id={address?.get(PRODUCT_PARAM) || null} />;
}
