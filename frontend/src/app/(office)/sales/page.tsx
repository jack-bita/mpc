// page.tsx — /sales/: Mauzo, what the shop sold, an office screen (SALE-17). The counter's own screen, which sells, is
// /sale/. The screen itself is features/sales/sales-screen.tsx; this page only reads the period from the address
// (?day=…, ?month=…, ?year=…, or ?first=…&last=…).
//
// useSearchParams, inside Suspense, as the build makes this page with no address, and Next.js needs the boundary to leave
// the part that reads one to the browser. It says the address again each time it changes, so a tap on a day of December,
// and the back arrow after it, both reach the screen, which stays the same one.
//
// "use client": every page in this app is a client component (ADR-0016).
"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { SalesScreen } from "@/features/sales/sales-screen";

export default function SalesPage() {
  return (
    <Suspense>
      <PeriodFromTheAddress />
    </Suspense>
  );
}

function PeriodFromTheAddress() {
  // Null outside a running Next.js app, though its type says otherwise: a test renders the page with no router, as
  // the every-page-in-English test does (language.test.tsx).
  const address: URLSearchParams | null = useSearchParams();
  return <SalesScreen asked={address} />;
}
