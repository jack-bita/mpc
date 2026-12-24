// last-sent.tsx — when each laptop last sent, under Mauzo's total (SALE-17), as drawn in the plan Jack approved
// (24 Dec 2026):
//
//   Laptop ya Dawa: imetuma 12:05
//   Kumbukumbu 3 zinasubiri kutumwa.
//   Laptop ya Vyakula: imetuma jana 18:40
//   Laptop ya ghala: bado haijatuma
//
// A sale reaches the server when its laptop has a network, so one still on a laptop is in neither the list nor the total.
// Baba, who knows the shop sold more, sees here why: the total holds what each laptop had sent by its time. The times are
// the server's own, so a laptop whose clock is wrong is still told right.
//
// A laptop with much to send does it a part at a time, and each part moves its time on. So what it said still waits on it
// stands under its time, in Hali ya vifaa's own words: the time alone would tell Baba that all of it had come (the
// review). Records, not sales: a laptop counts its clock-ins among them.
//
// The working laptops alone: a blocked one sends nothing, so its line would only grow old (Hali ya vifaa says that it is
// blocked). And only those of the sides whose sales the person sees, as the total holds no other's: the server names the
// devices of every side they work on (device-health.tsx).
//
// It asks nothing itself: the times come with the total, as one answer (sales.ts), so this never says a time newer than
// the total above it. One that never came is said in one plain line, no red box: the total and the sales above and below
// it are right, and the page asks again within the minute. A later one that fails leaves the lines last read, whose times
// are still true.
//
// "use client": it asks use-intl for words (use-client.test.ts).
"use client";

import { useTranslations } from "use-intl";

import type { DeviceHealth } from "@/features/devices/device-health";
import type { SideKeys } from "@/features/people/who-is-here";
import { dayBefore, formatTime } from "@/lib/format";
import { shopToday } from "@/offline/rules";

import { useDayWords } from "./period-switch";

export function LastSent({
  laptops,
  sides,
  today,
  timezone,
}: {
  /** `null` when the server could not say. */
  laptops: readonly DeviceHealth[] | null;
  /** The sides whose sales the person sees. */
  sides: readonly SideKeys[];
  /** The shop's today, as the page counts it. */
  today: string;
  timezone: string;
}) {
  const t = useTranslations("sales.sent");
  const health = useTranslations("device.health");
  const sent = useSentWords(today, timezone);
  if (laptops === null) return <p>{t("unknown")}</p>;
  const seen = new Set(sides.map((side) => side.id));
  const shown = laptops.filter(
    (laptop) => laptop.status === "active" && seen.has(laptop.home_side),
  );
  if (shown.length === 0) return null;
  return (
    // role="list" written out: Safari with VoiceOver stops calling a <ul> a list once its bullets are styled away.
    <ul role="list" aria-label={t("label")} className="grid gap-1">
      {shown.map((laptop) => (
        <li key={laptop.id}>
          {sent(laptop)}
          {/* Nothing for 0, nor for a laptop that never sent, which has said no number (null). */}
          {laptop.unsent_count ? (
            <>
              {" "}
              <span className="block">
                {health("waiting", { count: laptop.unsent_count })}
              </span>
            </>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

/** A laptop's line: the time alone for today, "jana" and the time for yesterday, and the day alone for one before, when
 * the hour no longer helps. */
function useSentWords(
  today: string,
  timezone: string,
): (laptop: DeviceHealth) => string {
  const t = useTranslations("sales.sent");
  const dayWords = useDayWords(today);
  return ({ name, last_synced_at: at }) => {
    if (at === null) return t("never", { laptop: name });
    const day = shopToday(timezone, Date.parse(at));
    const time = formatTime(at, timezone);
    // Not only on today itself: just after midnight a laptop may have sent on a day the page has not reached yet.
    if (day >= today) return t("today", { laptop: name, time });
    if (day === dayBefore(today)) return t("yesterday", { laptop: name, time });
    return t("onDay", { laptop: name, day: dayWords(day) });
  };
}
