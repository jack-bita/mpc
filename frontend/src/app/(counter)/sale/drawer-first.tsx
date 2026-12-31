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
// When it shows is the sale's to say (sale.tsx): between two sales, never over one. It takes the search's place, so it
// takes the keyboard too: to the button, so Enter opens the drawer, or to the words for someone with no button.
//
// "use client": it asks use-intl for words, in the browser.
"use client";

import { useEffect, useRef } from "react";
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
  // Undefined for the moment her row takes to be read again here: nothing is drawn until then.
  const may =
    row && device ? mayOpenDrawer(row, device.homeSide.id) : undefined;

  const place = useRef<HTMLDivElement>(null);
  const words = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // The search or the cash box she stood in went as this came, and the browser then gives the keyboard to the page
    // itself, where Enter does nothing. Only then: someone on *Toka* as midnight passes stays there.
    if (may === undefined || document.activeElement !== document.body) return;
    (place.current?.querySelector("button") ?? words.current)?.focus();
  }, [may]);

  if (!row || !device) return null;
  return (
    <div ref={place} className="grid max-w-md gap-6">
      <div
        ref={words}
        tabIndex={-1}
        className="grid gap-2 text-lg outline-none"
      >
        <p>{drawer("closed", { side: device.homeSide.name })}</p>
        <p>{t(may ? "openFirst" : "askManager")}</p>
      </div>
      {may && <OpenDrawer account={account} by={row.id} />}
    </div>
  );
}
