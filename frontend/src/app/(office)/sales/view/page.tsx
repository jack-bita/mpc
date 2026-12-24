// page.tsx — /sales/view/?id=…: one sale's own page, an office screen (SALE-17). The screen itself is
// features/sales/sale-page.tsx; this page only reads the sale's id from the address.
//
// A query string, not a [id] page: the app is plain files built ahead of time (ADR-0016), and a sale made today has no
// file of its own. useSearchParams reads it, inside Suspense: the build makes this page with no address, and Next.js
// needs the boundary to leave the part that reads one to the browser.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { SaleScreen } from "@/features/sales/sale-page";

export default function SalePage() {
  return (
    <Suspense>
      <SaleFromTheAddress />
    </Suspense>
  );
}

function SaleFromTheAddress() {
  // Null outside a running Next.js app, though its type says otherwise: a test renders the page with no router, as
  // the every-page-in-English test does (language.test.tsx).
  const address: URLSearchParams | null = useSearchParams();
  // An address with no id, or an empty one, names no sale: the screen says so, and asks nothing.
  return <SaleScreen id={address?.get("id") || null} />;
}
