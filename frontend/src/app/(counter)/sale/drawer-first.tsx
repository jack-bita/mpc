// drawer-first.tsx — what the Uza screen shows while this side's drawer isn't open today (CASH-1), in place of the sale:
// that it isn't, and *Fungua droo*, the Droo page's own button and sheet (open-drawer.tsx). A sale before the morning's
// count would leave a day whose evening count can't be checked: nobody could say what lay in the drawer before it.
//
//   Droo ya Dawa bado haijafunguliwa leo.
//   Fungua droo kwanza, kisha uuze.
//   [ Fungua droo ]
//
// Someone who sells but may not count this side's drawer (mayOpenDrawer) has no button, and reads whom to ask.
//
// When it shows is the sale's to say (sale.tsx): between two sales, never over one.
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import { useTranslations } from "use-intl";

import { useThisDevice } from "@/features/devices/this-device";
import { mayOpenDrawer } from "@/features/drawer/may-open-drawer";
import { usePersonAtCounter } from "@/features/login/at-the-counter";

import { OpenDrawer } from "../open-drawer";

export function DrawerFirst({
  account,
}: {
  /** The side's cash drawer, closed today. */
  account: string;
}) {
  const t = useTranslations("sale.drawer");
  const drawer = useTranslations("drawer");
  const device = useThisDevice();
  const row = usePersonAtCounter()?.row;
  // Never missing here, as the sale shows only to someone who may sell at this laptop; asked for the type checker.
  if (!row || !device) return null;

  const may = mayOpenDrawer(row, device.homeSide.id);
  return (
    <div className="grid max-w-md gap-6">
      <div className="grid gap-2 text-lg">
        <p>{drawer("closed", { side: device.homeSide.name })}</p>
        <p>{t(may ? "openFirst" : "askManager")}</p>
      </div>
      {may && <OpenDrawer account={account} by={row.id} />}
    </div>
  );
}
