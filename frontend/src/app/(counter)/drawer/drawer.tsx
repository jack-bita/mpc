// drawer.tsx — the Droo page (CASH-1): this side's cash drawer today. Closed, with *Fungua droo*; or open, with when, who
// and how much. Its evening count comes here too (CASH-3).
//
//   closed                                       open
//   Droo ya Dawa bado haijafunguliwa leo.        Droo ya Dawa imefunguliwa.
//   [ Fungua droo ]                              Leo saa 07:12 asubuhi · Asha · TSh 20,000
//
// It reads and writes the laptop alone (useDrawerToday, offline/drawer.ts), so it works the same with no internet (rule
// 5, ADR-0019), and turns to "open" by itself when a sync brings an opening typed on the side's other laptop.
//
// It never says how much should be in the drawer now (M7): whoever counts it in the evening must count the money, not
// copy a number off the screen.
//
// Only for someone who may count this side's drawer (mayOpenDrawer). The welcome offers *Droo* to them alone; this page
// asks again, as anyone at the counter may type its address.
//
// "use client": it asks use-intl for words, and reads the laptop's database, in the browser only.
"use client";

import { useRef } from "react";
import { useTranslations } from "use-intl";

import { Alert } from "@/components/design/alert";
import { PageHeader } from "@/components/design/page-header";
import { type ThisDevice, useThisDevice } from "@/features/devices/this-device";
import { mayOpenDrawer } from "@/features/drawer/may-open-drawer";
import { usePersonAtCounter } from "@/features/login/at-the-counter";
import { Decimal } from "@/lib/decimal";
import { dayPart, formatMoney, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { type Opening, useDrawerToday } from "@/offline/drawer";
import { useStaff } from "@/offline/reference";

import { NeedsAttention } from "../needs-attention";
import { OpenDrawer } from "../open-drawer";

export function DrawerScreen() {
  const t = useTranslations("drawer");
  const device = useThisDevice();
  const row = usePersonAtCounter()?.row;

  // Still reading who is here, or which laptop this is: the title alone, never a "not allowed" that flashes before
  // Asha's row arrives.
  const allowed =
    row && device ? mayOpenDrawer(row, device.homeSide.id) : undefined;

  return (
    <div className="grid max-w-md gap-6">
      {/* The way back to the welcome, the counter's home (OPS-13). */}
      <PageHeader title={t("title")} fallback="/" />
      {allowed === false && <Alert kind="info">{t("notAllowed")}</Alert>}
      {allowed === true && row && device && (
        <TheDrawer device={device} by={row.id} />
      )}
      {/* An opening the server refused, by who and how much: the drawer above then asks to be opened again. */}
      {allowed === true && <NeedsAttention />}
    </div>
  );
}

/** The drawer itself, for someone who may open it. Nothing while it is read: a "closed" that turns to "open" a moment
 * later would send her hand to a button about to go. */
function TheDrawer({ device, by }: { device: ThisDevice; by: string }) {
  const t = useTranslations("drawer");
  const drawer = useDrawerToday();
  // The line that says how the drawer stands. One line, whose words change, never a new one for each state: once she has
  // opened the drawer her button is gone, so the keyboard goes to this line, and a screen reader reads it; and the sheet
  // asks for that place as it goes, when a line only just drawn isn't there to be named yet.
  const line = useRef<HTMLParagraphElement>(null);
  if (drawer === undefined) return null;
  if (drawer.state === "noDrawer")
    return <Alert kind="info">{t("noDrawer")}</Alert>;

  const open = drawer.state === "open";
  return (
    <>
      <div className="grid gap-2">
        <p
          ref={line}
          tabIndex={-1}
          className={cn("text-lg outline-none", open && "font-semibold")}
        >
          {t(open ? "opened" : "closed", { side: device.homeSide.name })}
        </p>
        {open && (
          <OpenedBy opening={drawer.opening} timezone={device.shop.timezone} />
        )}
      </div>
      {!open && (
        <OpenDrawer
          account={drawer.account}
          by={by}
          afterOpening={() => line.current}
        />
      )}
    </>
  );
}

/** When, who and how much: "Leo saa 07:12 asubuhi · Asha · TSh 20,000". */
function OpenedBy({
  opening,
  timezone,
}: {
  opening: Opening;
  timezone: string;
}) {
  const t = useTranslations("drawer");
  const attendance = useTranslations("attendance");
  const staff = useStaff();
  // Her name comes a moment after the drawer: nothing until then, never "unknown" for someone the laptop does know.
  if (staff === undefined) return null;
  return (
    <p className="text-lg tabular-nums">
      {t("openedBy", {
        time: attendance("timeOfDay", {
          time: formatTime(opening.at, timezone),
          part: dayPart(opening.at, timezone),
        }),
        // Someone who left this very day is off the laptop's list (SYNC-3).
        name:
          staff.find((each) => each.id === opening.by)?.display_name ??
          t("unknownPerson"),
        amount: formatMoney(new Decimal(opening.cash)),
      })}
    </p>
  );
}
