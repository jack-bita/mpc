// sale.tsx — the Uza screen (SALE-3, 04's card): a sale at the shop's laptop, from the search to the cash, read
// from the laptop alone, so it works the same with no internet (rule 5, ADR-0019). It owns who may use it, and
// puts the search (find.tsx) on the page; the lines, the total and the cash come in the steps after this one.
// Nothing is saved yet: SALE-4 brings *Thibitisha*.
//
// Only for someone holding both selling keys on this laptop's side (maySell, SALE-15's two keys). The welcome
// offers *Uza* to them alone; this screen asks again, as anyone at the counter may type its address.
//
// "use client": it asks use-intl for words, and reads the laptop's database, in the browser only.
"use client";

import { useTranslations } from "use-intl";

import { Alert } from "@/components/design/alert";
import { PageHeader } from "@/components/design/page-header";
import { useThisDevice } from "@/features/devices/this-device";
import { usePersonAtCounter } from "@/features/login/at-the-counter";
import { maySell } from "@/features/sales/may-sell";

import { FindProducts } from "./find";

export function SaleScreen() {
  const t = useTranslations("sale");
  const device = useThisDevice();
  const person = usePersonAtCounter();

  // Still reading who is here, or which laptop this is: the title alone, never a "not allowed" that flashes
  // before Asha's row arrives.
  const allowed =
    person?.row && device ? maySell(person.row, device.homeSide.id) : undefined;

  return (
    <div className="flex flex-col gap-6">
      {/* The way back to the welcome, the counter's home (OPS-13). */}
      <PageHeader title={t("title")} fallback="/" />
      {allowed === false && <Alert kind="info">{t("notAllowed")}</Alert>}
      {allowed === true && <FindProducts />}
    </div>
  );
}
