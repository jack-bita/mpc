// news-line.tsx — the one line on a product's page that says what a Sheet just did: "Pumba ya mahindi haiuzwi tena."
// (CAT-9), "Kipimo Kilo kimeongezwa kwenye Pumba ya mahindi." (CAT-11). One line for every Sheet on the page, so the last thing
// done is the only thing said: two lines, from two Sheets, would leave the older one standing as if it were news.
//
// Always on the page, empty and hidden until something happens: a role="status" box is read when its words change, and
// one that appears with them in it may not be (offline-banner.tsx). A Sheet gives it the keyboard as it closes after a
// change (`ref`, sheet.tsx's finalFocus), so a screen reader says it.
//
// And `Arrived`: the line another page left for this one as it moved here (page-news.ts), with the keyboard on it as
// the page opens: on a product's page after Bidhaa mpya or Badilisha, and on Bidhaa after a side's Ondoa took the
// product off every side the person sees (CAT-11's review).
//
// "use client": it keeps state, and the page that uses it is a client part (use-client.test.ts).
"use client";

import { useEffect, useRef, useState } from "react";

import { Alert, AlertDescription } from "@/components/design/alert";

/** The page's line: `element` where it shows, `say` after a change, `clear` as a Sheet opens, `ref` for the keyboard. */
export function useNewsLine() {
  const [news, setNews] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  return {
    element: (
      <div
        ref={ref}
        tabIndex={-1}
        className={news ? "outline-none" : "sr-only"}
      >
        <Alert kind="info">
          {news ? <AlertDescription>{news}</AlertDescription> : null}
        </Alert>
      </div>
    ),
    say: (sentence: string) => setNews(sentence),
    clear: () => setNews(null),
    ref,
  };
}

export type NewsLine = ReturnType<typeof useNewsLine>;

/** The line left by the page before, with the keyboard on it as it shows. */
export function Arrived({ sentence }: { sentence: string }) {
  const line = useRef<HTMLDivElement>(null);
  useEffect(() => line.current?.focus(), []);
  return (
    <div ref={line} tabIndex={-1} className="outline-none">
      <Alert kind="info">
        <AlertDescription>{sentence}</AlertDescription>
      </Alert>
    </div>
  );
}
