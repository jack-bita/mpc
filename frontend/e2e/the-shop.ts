// the-shop.ts — what the browser tests share (UI-6, SYNC-11): the demo shop's people and logins, the story's
// two browsers as fixtures, a new laptop joining the shop, a seller logging in by PIN, opening the morning's drawer
// (CASH-1) and looking a product up on *Uza*, the manager opening *Mauzo* and reading its total (SALE-17), how many
// rows the laptop's own database holds, and days as the date boxes and the page write them (ATT-9's review). Not a test
// itself: Playwright runs only *.spec.ts files.
//
// The shop is the demo's, made by the demo seed (`manage.py seed_demo`, backend/apps/demo/services.py) on an
// empty database as the test container starts, as the demo does (backend/start-demo.sh, compose.e2e.yml),
// before the tests run (scripts/run_e2e.sh): the same shop and people a visitor of the demo meets. The tests
// share that one database and run one at a time (playwright.config.ts), so each pairs a laptop of its own.
//
// The words come from the Swahili book (messages/sw.json), the app's default language, never typed here: a
// reworded button moves the tests with it, and a word the screen lost fails them.
import {
  type BrowserContext,
  test as base,
  devices,
  expect,
  type Locator,
  type Page,
} from "@playwright/test";

import sw from "../messages/sw.json";

// The demo's logins, as the demo seed makes them (PEOPLE in backend/apps/demo/services.py), public on purpose:
// change both together. If they ever differ, a login fails at once, so the mismatch can't hide.
export const MANAGER_EMAIL = "meneja@example.com";
export const MANAGER_PASSWORD = "jaribu-demo";

/** A seller of the seed's: her tile shows her full name, her welcome her short one; her PIN is the seed's. */
export interface Seller {
  fullName: string;
  name: string;
  pin: string;
}

// Asha sells on Dawa, one of the demo's two sides, the one the manager gives each new laptop.
export const ASHA: Seller = {
  fullName: "Asha Mfano",
  name: "Asha",
  pin: "2580",
};
export const SIDE = "Dawa";

// Baraka sells on Vyakula, the other. Only open-drawer.spec.ts puts a laptop there, so its drawer is still closed when
// that story starts, whatever ran before it.
export const BARAKA: Seller = {
  fullName: "Baraka Mfano",
  name: "Baraka",
  pin: "1470",
};
export const OTHER_SIDE = "Vyakula";

/** A sentence from the word book with its {names} filled in, as use-intl fills them on the screen. */
export function words(
  sentence: string,
  values: Record<string, string>,
): string {
  return sentence.replace(
    /\{(\w+)\}/g,
    (_, name: string) => values[name] ?? `{${name}}`,
  );
}

/** A regular expression's text that matches `text` as it is, its dots and brackets too. */
export function exactly(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** A sentence of the book with each {name} matching `pattern`, as a page fills it with words a test can't know:
 * "Idhinisha {month}" with "\\S+ \\d{4}" → /^Idhinisha \S+ \d{4}$/. */
export function shaped(sentence: string, pattern: string): RegExp {
  const parts = sentence.split(/\{\w+\}/).map(exactly);
  return new RegExp(`^${parts.join(pattern)}$`);
}

/** `count` days after `day`, both as a date box writes them: "2026-11-15", 2 → "2026-11-17". Days only, in UTC, so no
 * zone moves it. */
export function daysAfter(day: string, count: number): string {
  const next = new Date(`${day}T00:00:00Z`);
  next.setUTCDate(next.getUTCDate() + count);
  return next.toISOString().slice(0, 10);
}

/** The 1st of the month before `day`'s, as a date box writes it: "2026-11-28" → "2026-10-01", and "2027-01-05" →
 * "2026-12-01". The demo seed's first day, where its rules, its people and their days start (DATA-2,
 * `_history_starts` in backend/apps/demo/services.py): change both together. In UTC, as daysAfter. */
export function firstOfLastMonth(day: string): string {
  const first = new Date(`${day.slice(0, 7)}-01T00:00:00Z`);
  first.setUTCMonth(first.getUTCMonth() - 1);
  return first.toISOString().slice(0, 10);
}

/** "2026-11-16" as the page writes a day: "16/11/2026" (formatDay, src/lib/format.ts). */
export function asShown(day: string): string {
  const [year, month, date] = day.split("-");
  return `${date}/${month}/${year}`;
}

// How many laptops the stories have opened so far, for the network each one is on (below).
let laptops = 0;

/** The network the next story's laptop is on: 192.0.2.1, then 192.0.2.2, addresses kept for examples, which belong to
 * nobody. A shop may ask for 10 pairings an hour from its one network (03 §5.10), and the stories are eleven laptops in
 * five minutes: visitors and shops of their own, not one shop asking eleven times. On the real server Caddy, in front,
 * writes the caller's address in this header (X-Forwarded-For); here nothing stands in front, so the test writes it. The
 * limit itself is untouched: the server's own tests hold it (test_pairing_throttles.py). Honest limit: Meneja, one
 * person, confirms at most 10 codes an hour, and nine stories have him confirm one. */
function aNetworkOfItsOwn(): Record<string, string> {
  laptops += 1;
  return { "X-Forwarded-For": `192.0.2.${String(laptops)}` };
}

// The story's two browsers, as fixtures: Playwright opens each before a test that names it, and closes it
// after that test, passed or failed. After, not inside the test: Playwright takes a failed test's screenshots
// and trace first, so a red run keeps its pictures. Each is a context, a browser that never saw the site: no
// cookie, no saved device. By hand that took a second browser (UI-4: Incognito windows share one session).
// `provide`, the name Playwright's own docs call `use`: hands the fixture to the test and waits for it to end.
export const test = base.extend<{
  laptop: BrowserContext;
  managersPhone: BrowserContext;
}>({
  // The shop's new laptop, with a clock the test can move: the idle lock waits 15 minutes, and a test can't.
  // Put in before the first page, so every timer the app starts runs on it. It keeps normal time until moved.
  // Allowed the camera, as the manager allows it once as a laptop is set up (ATT-3); the camera itself is
  // Chromium's pretend one (playwright.config.ts).
  laptop: async ({ browser }, provide) => {
    const laptop = await browser.newContext({
      permissions: ["camera"],
      extraHTTPHeaders: aNetworkOfItsOwn(),
    });
    await laptop.clock.install();
    await provide(laptop);
    await laptop.close();
  },
  // The manager's own phone, at a phone's size and with touch, as UI-5's hand test could only pretend with a
  // laptop's Chrome.
  managersPhone: async ({ browser }, provide) => {
    const phone = await browser.newContext({ ...devices["Pixel 7"] });
    await provide(phone);
    await phone.close();
  },
});

export { expect };

/**
 * A new laptop joins the shop: it asks and shows a code, the manager logs in on their phone and confirms it
 * by name for one side, Dawa unless the story says another, and the laptop then shows the shop's people. Three steps
 * of the story, each named in the report.
 */
export async function aLaptopJoins(
  counter: Page,
  phone: Page,
  laptopName: string,
  side: string = SIDE,
): Promise<void> {
  const code =
    await test.step("a new laptop asks to join the shop and shows its code", async () => {
      await counter.goto("/");
      await expect(
        counter.getByRole("heading", { name: sw.home.title }),
      ).toBeVisible();
      await counter
        .getByRole("link", { name: sw.device.register.title, exact: true })
        .click();
      await counter
        .getByRole("button", { name: sw.device.register.start })
        .click();
      // The server made a waiting request and gave this browser its key: the code is on show, in two
      // halves to read out across the counter (codeForReading, src/features/devices/pairing.ts).
      await expect(
        counter.getByRole("heading", { name: sw.device.register.giveCode }),
      ).toBeVisible();
      const shown = counter.getByText(/^[A-Z0-9]{4}-[A-Z0-9]{4}$/);
      await expect(shown).toBeVisible();
      return shown.innerText();
    });

  await test.step("the manager logs in on their phone and confirms the code", async () => {
    await phone.goto("/login/");
    await phone.getByLabel(sw.login.password.name).fill(MANAGER_EMAIL);
    // exact: the eye beside the box is labelled "Onyesha nenosiri", which holds the word too.
    await phone
      .getByLabel(sw.login.password.password, { exact: true })
      .fill(MANAGER_PASSWORD);
    await phone
      .getByRole("button", { name: sw.login.password.send, exact: true })
      .click();
    // The office's home page, where a password's login lands (UI-5).
    await phone
      .getByRole("link", { name: sw.device.office.title, exact: true })
      .click();
    await phone
      .getByRole("button", { name: sw.device.office.register, exact: true })
      .click();
    await phone.getByLabel(sw.device.office.code).fill(code);
    await phone.getByLabel(sw.device.office.name).fill(laptopName);
    await phone.getByRole("radio", { name: side }).click();
    await phone
      .getByRole("button", { name: sw.device.office.confirm, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(sw.device.office.registered, { device: laptopName }),
      ),
    ).toBeVisible();
  });

  await test.step("the laptop sees the manager's yes and shows the shop's people", async () => {
    // The laptop asks every 3 seconds while it waits (WAIT_CHECK_EVERY, register-this-device.tsx), so
    // the yes can take a little longer than one look's usual 5 seconds.
    await expect(
      counter.getByRole("heading", { name: sw.device.register.done }),
    ).toBeVisible({ timeout: 10_000 });
    await counter
      .getByRole("link", { name: sw.device.register.continue })
      .click();
    await expect(
      counter.getByRole("heading", { name: sw.login.picker.title }),
    ).toBeVisible();
  });
}

/** Her tile, then her four digits: the 4th sends the PIN, with no OK key (pin-pad.tsx). The PIN screen's
 * heading is her name, so whoever tapped the wrong tile sees it before typing (pin-login.tsx). Done once her
 * welcome shows, whether the server or the laptop said yes. */
export async function logsIn(counter: Page, seller: Seller): Promise<void> {
  await counter.getByRole("button", { name: seller.fullName }).click();
  await expect(
    counter.getByRole("heading", { name: seller.fullName }),
  ).toBeVisible();
  await expect(counter.getByText(sw.login.pin.typePin)).toBeVisible();
  for (const digit of seller.pin) {
    await counter.getByRole("button", { name: digit, exact: true }).click();
  }
  await expect(
    counter.getByRole("heading", {
      name: words(sw.login.welcome, { name: seller.name }),
    }),
  ).toBeVisible();
}

/** The *Fungua droo* button, on *Droo* and on *Uza* while this side's drawer isn't open today (CASH-1). */
export function drawerButton(counter: Page): Locator {
  return counter.getByRole("button", { name: sw.drawer.open, exact: true });
}

/** Opens this side's drawer with the money counted in it, typed as `counted`, from whichever screen asks for it. */
export async function opensTheDrawer(
  counter: Page,
  counted: string,
): Promise<void> {
  await drawerButton(counter).click();
  const sheet = counter.getByRole("dialog", { name: sw.drawer.sheet.title });
  await sheet.getByLabel(sw.drawer.sheet.amount).fill(counted);
  await sheet
    .getByRole("button", { name: sw.drawer.sheet.save, exact: true })
    .click();
  // The sheet goes by itself, once the screen under it has read the drawer open.
  await expect(sheet).toBeHidden();
}

/** From the welcome to *Uza*, ready to sell. *Uza* asks for the day's drawer first, if nobody has opened it (CASH-1):
 * the stories share one shop, so whichever sells first on a side opens it, and the others meet it open. */
export async function opensUza(counter: Page): Promise<void> {
  await counter.getByRole("link", { name: sw.sale.title, exact: true }).click();
  await expect(
    counter.getByRole("heading", { level: 1, name: sw.sale.title }),
  ).toBeVisible();
  // One of the two comes, once the laptop has read its drawer: never decided before, while the page shows neither.
  const search = counter.getByRole("searchbox", { name: sw.sale.find.search });
  await expect(search.or(drawerButton(counter))).toBeVisible();
  if (await drawerButton(counter).isVisible())
    await opensTheDrawer(counter, "20000");
  await expect(search).toBeVisible();
}

/** Looks a product up on *Uza* by what she types: its box in the list, with its stock and its sizes. The stories share
 * one shelf, so each sells a product no other counts: only sale-offline.spec.ts sells Amitraz, bottle by bottle. */
export async function findsOnUza(
  counter: Page,
  typed: string,
  product: string,
): Promise<Locator> {
  const search = counter.getByRole("searchbox", { name: sw.sale.find.search });
  await search.fill(typed);
  const found = counter.getByRole("listitem", { name: product, exact: true });
  await expect(found).toBeVisible();
  return found;
}

/** How many rows a drawer of the laptop's own database holds: the PIN checks it keeps (SYNC-10), or the stock notes
 * that wait for the server's count (pending effects). Read from the database itself, inside the page. */
export function rowsIn(
  counter: Page,
  drawer: "pin_checks" | "pending_effects",
): Promise<number> {
  return counter.evaluate(async (name) => {
    // The shop's database is named by the shop's id, from the device's saved copy (this-device.ts, db.ts).
    const saved = JSON.parse(localStorage.getItem("mpc.device") ?? "null") as {
      device?: { shop?: { id?: string } };
    } | null;
    const shopId = saved?.device?.shop?.id;
    if (shopId === undefined) throw new Error("this laptop has no shop");
    return new Promise<number>((done, failed) => {
      const opening = indexedDB.open(`mpc-shop-${shopId}`);
      opening.onerror = () => failed(opening.error);
      opening.onsuccess = () => {
        const db = opening.result;
        const counting = db.transaction(name).objectStore(name).count();
        counting.onsuccess = () => {
          db.close();
          done(counting.result);
        };
        counting.onerror = () => failed(counting.error);
      };
    });
  }, drawer);
}

/** The green line a kept sale shows, its receipt's number caught, which starts with the letter of the laptop's side:
 * "Mauzo yamehifadhiwa · Risiti D3-0001". */
export const KEPT = new RegExp(
  exactly(sw.sale.confirm.kept).replace("\\{number\\}", "([A-Z]\\d+-\\d{4})"),
);

/** Opens *Mauzo* from the office's home, on today, on a phone whose manager is logged in (SALE-17, DATA-9). */
export async function opensMauzo(phone: Page) {
  await phone.goto("/office/");
  await phone.getByRole("link", { name: sw.sales.title, exact: true }).click();
  await expect(
    phone.getByRole("heading", { level: 1, name: sw.sales.title }),
  ).toBeVisible();
}

/** A page of Mauzo's total, a period's or a sale's: "Jumla TSh 8,000", in whole shillings, never a float. */
export async function theTotal(phone: Page): Promise<bigint> {
  const total = phone.getByText(
    new RegExp(`^${exactly(sw.sales.total)}\\s*TSh`),
  );
  await expect(total).toBeVisible();
  return BigInt((await total.innerText()).replace(/\D/g, ""));
}
