# Media

Pictures the README and the write-ups show. Each one is made from the live demo, with its fake shop and people only.

## offline-sale.gif

The README's GIF (FOLIO-4): Asha sells a sprayer with no internet, the laptop keeps the sale, and it is sent by itself once the internet is back. Five pictures, 720 × 696, about 15 seconds a loop, 100 KB.

Made on 23 December 2026 as the clock-in's below was, with these differences:

1. The steps: *Jaribu demo*, Asha's tile, her PIN, *Uza*, "pampu" in the search, the network off, the sprayer (45,000), 50,000 in the cash box, *Thibitisha*, *Mahudhurio*, the network back, then a wait for *Kumbukumbu zote zimetumwa*. The network goes off only once the service worker looks after the page (`navigator.serviceWorker.controller`), about a minute after the first visit to the demo.
2. *Mahudhurio* shows the camera, so Chromium was given a drawn face as its pretend one: `--use-fake-device-for-media-stream` with `--use-file-for-fake-video-capture=<file>.y4m`. Its own test picture is a green frame with a moving circle.
3. The product is one nobody had sold on the demo that day. The demo had received no goods then, so every product started at 0, and one already sold showed a stock below 0; since DATA-9 its shelves hold goods, and the stock beside a product is above 0. With the search's list open, as here, the sale's line and its stock warning are out of the picture's window.
4. The first three pictures stay 2.6 s each, then 3.2 s and 3.8 s.
5. The drawer came later (CASH-1): *Uza* now asks for it before the first sale of the day. To make the GIF again, open it after *Uza* and before the first picture: *Fungua droo*, an amount such as 20,000, *Fungua*. Then go on with "pampu".

Make it again when *Uza* or *Mahudhurio* changes its look.

## offline-clock-in.gif

The first write-up's GIF (FOLIO-2), the README's until FOLIO-4: Asha clocks in with no internet, the laptop keeps the record, and it is sent by itself once the internet is back. Five pictures, 720 × 696, about 14 seconds a loop, 83 KB.

How it was made, on 15 November 2026:

1. A Playwright script opened the live demo in a fresh Chromium: a 720 × 640 window, Swahili (`sw-TZ`), Tanzania's clock. It took the steps of `frontend/e2e/one-tap-demo.spec.ts`: *Jaribu demo*, Asha's tile, her PIN, *Mahudhurio*, the network off (`setOffline`), *Ingia kazini*, the network back, then a wait for *Kumbukumbu zote zimetumwa*.
2. It took a screenshot at five moments, and put each on a page with a caption strip under it: the app's green (`#15803d`), Source Sans 3 from `frontend/src/fonts/`.
3. A Pillow script joined the five pictures into the GIF: 2.2 s each for the first three, then 3.2 s and 3.8 s, looping. Each picture has its own 256 colours, with no dithering. One set shared by all five turned the white page faint grey.

The scripts were kept outside the repo, as this was one job. The clock-in has taken a photo since ATT-3, which this GIF, made before it, doesn't show; its caption in the write-up says so.
