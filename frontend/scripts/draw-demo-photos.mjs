// draw-demo-photos.mjs — turns the demo's drawn product pictures into the JPEGs its seed sets (CAT-8).
//
// The demo's Bidhaa shows five products with a photo, so a visitor sees the feature: Pumba ya mahindi, Layers mash,
// Chumvi ya madini, Ivermectin 1% 50 ml and Amitraz 12.5% 100 ml. Each is a drawing, made up, with no words and no
// brand (rule 10), kept as SVG beside its JPEG in backend/apps/demo/photos/, where the seed reads the JPEG
// (apps/demo/products.py). A JPEG, as the phone's shrinking makes one (shrink-photo.ts): the server takes only a JPEG
// or a WebP, checked by its first bytes (apps/control/services.py).
//
// Why Playwright's Chromium: the browser tests already use it (e2e/), so turning a drawing into a picture needs no new
// package. Why a script: anyone can read how the photos are made and make them again. The JPEGs are committed: the seed
// never runs this. Run it again only when a drawing changes, from frontend/:
//   node scripts/draw-demo-photos.mjs
//
// Each comes out 800 × 800, a product photo's longest side (PRODUCT_PHOTO), at the best quality under about 60 KB,
// as the phone's own shrinking aims (shrink-photo.ts).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const HERE = dirname(fileURLToPath(import.meta.url));
const PHOTOS = resolve(HERE, "../../backend/apps/demo/photos");

/** A product photo's longest side, and the size aimed at: PRODUCT_PHOTO in src/lib/shrink-photo.ts. */
const SIDE = 800;
const AIM = 60 * 1024;
/** The qualities tried, best first, as shrink-photo.ts tries them. */
const QUALITIES = [85, 75, 65, 55, 45];

const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: SIDE, height: SIDE },
  });
  for (const drawing of readdirSync(PHOTOS).filter((name) =>
    name.endsWith(".svg"),
  )) {
    const svg = readFileSync(join(PHOTOS, drawing), "utf8");
    await page.setContent(
      `<!doctype html><html><body style="margin:0">${svg}</body></html>`,
    );
    const photo = join(PHOTOS, `${basename(drawing, ".svg")}.jpg`);
    // The best quality that fits, as the phone keeps the best that fits.
    for (const quality of QUALITIES) {
      await page.screenshot({
        path: photo,
        type: "jpeg",
        quality,
        clip: { x: 0, y: 0, width: SIDE, height: SIDE },
      });
      if (statSync(photo).size <= AIM) break;
    }
    console.log(`${basename(photo)}: ${statSync(photo).size} bytes`);
  }
} finally {
  await browser.close();
}
