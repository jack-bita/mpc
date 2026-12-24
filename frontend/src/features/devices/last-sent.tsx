// last-sent.tsx — when each laptop last sent, under Mauzo's total (SALE-17) and Mzigo's list (STK-10), as drawn in the
// plans Jack approved (24 Dec 2026):
//
//   Laptop ya Dawa: imetuma 12:05
//   Kumbukumbu 3 zinasubiri kutumwa.
//   Laptop ya Vyakula: imetuma jana 18:40
//   Laptop ya ghala: bado haijatuma
//
// A sale reaches the server when its laptop has a network, so one still on a laptop is in neither the list of sales nor
// the total, and its goods still count on the shelf. Baba, who knows the shop sold more, sees here why: the numbers hold
// what each laptop had sent by its time. The times are the server's own, so a laptop whose clock is wrong is still told
// right.
//
// A laptop with much to send does it a part at a time, and each part moves its time on. So what it said still waits on it
// stands under its time, in Hali ya vifaa's own words: the time alone would tell Baba that all of it had come (SALE-17's
// review). Records, not sales: a laptop counts its clock-ins among them.
//
// The working laptops alone: a blocked one sends nothing, so its line would only grow old (Hali ya vifaa says that it is
// blocked). And only those of the sides whose numbers are on show: the server names the devices of every side the person
// works on (device-health.tsx).
//
// The part asks nothing itself: the times come with the numbers, as one answer (whenLaptopsSent, called by sales.ts and
// stock.ts before their own read), so it never says a time newer than the numbers it stands under. One that never came is
// said in one plain line, no red box: the numbers are right, and the page asks again within the minute. A later one that
// fails leaves the lines last read, whose times are still true.
//
// "use client": it asks use-intl for words (use-client.test.ts).
"use client";

import type { QueryClient } from "@tanstack/react-query";
import { useTranslations } from "use-intl";

import { useDayWords } from "@/features/sales/period-switch";
import { dayBefore, formatTime } from "@/lib/format";
import { shopToday } from "@/offline/rules";

import {
  askDeviceHealth,
  DEVICE_HEALTH,
  type DeviceHealth,
} from "./device-health";

/** When each laptop last sent, as the server says now; or, when it can't say, as it last did, which still holds for
 * numbers read after it; or `null`, when it never did. A failure here is no reason to show no numbers.
 *
 * Call it before the read of the numbers, never beside it: a sale that lands between the two is then in the numbers,
 * though its laptop's time doesn't say so yet. The other way round, a time would stand over numbers without that sale.
 *
 * `goodFor`: how old, in milliseconds, an answer may be and still do, 0 to ask each time. An old one is still true, as
 * above, only less fresh. */
export async function whenLaptopsSent(
  store: QueryClient,
  goodFor = 0,
): Promise<DeviceHealth[] | null> {
  try {
    return await store.fetchQuery({
      queryKey: DEVICE_HEALTH,
      queryFn: askDeviceHealth,
      staleTime: goodFor,
      // The numbers wait for it, so no second try: the next minute is one.
      retry: false,
    });
  } catch {
    return store.getQueryData<DeviceHealth[]>(DEVICE_HEALTH) ?? null;
  }
}

export function LastSent({
  laptops,
  sides,
  today,
  timezone,
}: {
  /** `null` when the server could not say. */
  laptops: readonly DeviceHealth[] | null;
  /** The sides whose numbers are on show. */
  sides: readonly { id: string }[];
  /** The shop's today, as the page around it counts it. */
  today: string;
  timezone: string;
}) {
  const t = useTranslations("device.sent");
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
  const t = useTranslations("device.sent");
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
