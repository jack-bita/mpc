// open-drawer.tsx — the *Fungua droo* button and the sheet it opens (CASH-1), for every counter screen that meets a
// drawer nobody opened today: the Droo page, and the sale screen, which waits for it.
//
// The sheet's file is fetched only at the tap (lazy): it brings Base UI's dialog, about 20 KB, which would take the sale
// screen past the counter's budget (03 §14) for a button pressed once a day. The service worker keeps every built file,
// so it opens with no internet too.
//
// A screen shows this only while the drawer is closed (useDrawerToday), so once it is open the button and the sheet go
// together, whoever opened it: she, or the side's other laptop, by a sync that lands while she types. Whether the sheet
// is open is kept here for the same reason: it goes with them, so tomorrow's closed drawer never opens it by itself.
//
// "use client": it asks use-intl for words, and keeps whether the sheet is open, in the browser.
"use client";

import { lazy, Suspense, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/design/button";

const OpenDrawerSheet = lazy(() => import("./open-drawer-sheet"));

export function OpenDrawer({
  account,
  by,
  afterOpening,
}: {
  /** The side's cash drawer. */
  account: string;
  /** Who is at the counter: a staff id. The opening is in their name. */
  by: string;
  /** Where the keyboard goes once the drawer is open, as this button goes with the sheet: something on the page already
   * while the drawer is closed, as the sheet asks before the page has drawn what comes next. None where what comes next
   * takes the keyboard by itself, as the sale's search does. */
  afterOpening?: () => HTMLElement | null;
}) {
  const t = useTranslations("drawer");
  const [asking, setAsking] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  // Whether the sheet goes by Ghairi: the keyboard then goes back to the button. Read as the sheet goes, after the draw
  // that took it away, so a ref, not the state (record-advance.tsx).
  const cancelled = useRef(false);
  return (
    <>
      <Button
        ref={button}
        size="big"
        onClick={() => {
          cancelled.current = false;
          setAsking(true);
        }}
      >
        {t("open")}
      </Button>
      {asking ? (
        <Suspense fallback={null}>
          <OpenDrawerSheet
            account={account}
            by={by}
            onClose={() => {
              cancelled.current = true;
              setAsking(false);
            }}
            finalFocus={() =>
              cancelled.current ? button.current : afterOpening?.()
            }
          />
        </Suspense>
      ) : null}
    </>
  );
}
