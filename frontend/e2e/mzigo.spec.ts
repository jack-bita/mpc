// mzigo.spec.ts — the owner's page of stock, end to end (STK-10): what Asha sells at the counter is off the shelf on
// *Mzigo* once her laptop has sent it, and a medicine opens to its lots, the first to end on top.
//
//   Asha sells two packets of Vitamini ya kuku, and the laptop sends the sale.
//   Meneja, on a phone   Vitamini ya kuku 100 g: two packets fewer than before · "Laptop Rafu: imetuma 12:05"
//   Asha, on the laptop  the same number, from Mzigo on her welcome: her side alone, with no tabs; and from there the
//                        three batches that expire soon (STK-11)
//                        Ivermectin 1% 50 ml: IVM-014 chupa 8 · IVM-021 chupa 20
//
// The page's own tests (features/stock/*.test.tsx) fake the server's answers, and the server's tests open no page: only
// here do the counter's sale, the push, the stock book and this page meet.
//
// The tests share one database, and a shelf is counted here before and after a sale, so no other story may sell this
// product (findsOnUza, the-shop.ts). Vitamini ya kuku, as the demo always has enough of it: 11 packets on the emptiest
// morning of the coming year, worked out from its goods and its past sales (backend/apps/demo). The medicines' lots are
// safe from every story: nobody can sell a product that tracks them before SALE-8.
import type { Page } from "@playwright/test";

import sw from "../messages/sw.json";
import type { components } from "../src/api/schema";

import {
  aLaptopJoins,
  ASHA,
  exactly,
  expect,
  findsOnUza,
  KEPT,
  logsIn,
  MANAGER_EMAIL,
  MANAGER_PASSWORD,
  opensUza,
  SIDE,
  test,
  words,
} from "./the-shop";

type PushBatch = components["schemas"]["PushBatchRequest"];
type PushAnswer = components["schemas"]["PushAnswer"];

const STOCK = sw.stockPage;
const PUSH = "/api/sync/v1/push/";
const PULL = "/api/sync/v1/pull/";
// This story's own laptop: the tests share one database, so each pairs its own.
const LAPTOP = "Laptop Rafu";
// From the demo's products and goods (backend/apps/demo/products.py, goods.py): change both together.
const VITAMIN = "Vitamini ya kuku 100 g";
const PACKET = "Pakiti 100 g";
const IVERMECTIN = "Ivermectin 1% 50 ml";
const LOTS = [
  { number: "IVM-014", left: "chupa 8" },
  { number: "IVM-021", left: "chupa 20" },
] as const;

const DATE = "\\d{2}/\\d{2}/\\d{4}";
/** "Laptop Rafu: imetuma 12:05", at whatever minute the test runs. */
const SENT_TODAY = new RegExp(
  `^${exactly(words(sw.device.sent.today, { laptop: LAPTOP, time: "TIME" })).replace("TIME", "\\d{2}:\\d{2}")}$`,
);

/** Opens *Mzigo* from the office's home, on a phone whose manager is logged in: on Dawa, the first of the two sides. */
async function opensMzigo(phone: Page) {
  await phone.goto("/office/");
  await phone.getByRole("link", { name: STOCK.title, exact: true }).click();
  await expect(
    phone.getByRole("heading", { level: 1, name: STOCK.title }),
  ).toBeVisible();
  await expect(phone.getByRole("tab", { name: SIDE })).toHaveAttribute(
    "aria-selected",
    "true",
  );
}

/** Looks a product up by what is typed: its line, once it is the only one left. */
async function findsOnMzigo(phone: Page, typed: string, product: string) {
  await phone.getByRole("searchbox", { name: STOCK.search }).fill(typed);
  const lines = phone
    .getByRole("list", { name: words(STOCK.listLabel, { side: SIDE }) })
    .getByRole("listitem");
  await expect(lines).toHaveCount(1);
  await expect(
    lines.getByRole("link", { name: product, exact: true }),
  ).toBeVisible();
  return lines;
}

/** How many packets of the vitamin *Mzigo* says are left. */
async function packetsLeft(phone: Page): Promise<number> {
  const line = await findsOnMzigo(phone, "vitamini", VITAMIN);
  const left = /pakiti (\d+)/.exec(await line.innerText())?.[1];
  expect(left).toBeDefined();
  return Number(left);
}

test("what Asha sells is off the manager's Mzigo once her laptop has sent it", async ({
  laptop,
  managersPhone,
}) => {
  const counter = await laptop.newPage();
  const phone = await managersPhone.newPage();

  const firstPull = counter.waitForResponse(
    (answer) => new URL(answer.url()).pathname === PULL && answer.ok(),
  );
  await aLaptopJoins(counter, phone, LAPTOP);

  const before =
    await test.step("the manager looks at the shelf before the sale", async () => {
      await opensMzigo(phone);
      return packetsLeft(phone);
    });

  await test.step("Asha sells two packets, and the laptop sends the sale", async () => {
    await firstPull;
    await logsIn(counter, ASHA);
    await opensUza(counter);
    const vitamin = await findsOnUza(counter, "vitamini", VITAMIN);
    // Each tap adds one more to the sale's one line.
    for (let tap = 0; tap < 2; tap += 1)
      await vitamin.getByRole("button", { name: PACKET }).click();
    await counter.getByLabel(sw.sale.cash.given).fill("10000");

    // The push that carries the sale, answered: the server holds it now, and its stock with it (SALE-15).
    const taken = counter.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === PUSH &&
        response.ok() &&
        (response.request().postDataJSON() as PushBatch).documents.some(
          (document) => document.type === "sale",
        ),
      { timeout: 20_000 },
    );
    await counter
      .getByRole("button", { name: sw.sale.confirm.action, exact: true })
      .click();
    await expect(counter.getByText(KEPT)).toBeVisible();
    const { answers } = (await (await taken).json()) as PushAnswer;
    // Everything it sent: the sale, and with it the drawer's opening, if that was still on the laptop.
    expect(new Set(answers.map((answer) => answer.status))).toEqual(
      new Set(["accepted"]),
    );
  });

  await test.step("the manager's Mzigo has two packets fewer, and says when the laptop sent", async () => {
    // Opened anew: the page would ask again by itself within the minute, which stock-left-open.test.tsx covers.
    await opensMzigo(phone);
    expect(await packetsLeft(phone)).toBe(before - 2);
    await expect(phone.getByText(SENT_TODAY)).toBeVisible();
  });

  await test.step("Asha reads the same from her welcome, on her own side alone", async () => {
    // Logged in by PIN, she never sees the office's home page: her welcome is her only way to Mzigo.
    await counter
      .getByRole("button", { name: sw.pageHeader.back, exact: true })
      .click();
    await counter.getByRole("link", { name: STOCK.title, exact: true }).click();
    await expect(
      counter.getByRole("heading", { level: 1, name: STOCK.title }),
    ).toBeVisible();
    expect(await packetsLeft(counter)).toBe(before - 2);
    await expect(counter.getByRole("tab")).toHaveCount(0);
    // And what expires soon, from there: a page the manager opens too (expiring.spec.ts), here by a seller's own login.
    await counter
      .getByRole("link", { name: `${STOCK.expiring.title}: 3`, exact: true })
      .click();
    await expect(
      counter
        .getByRole("list", { name: STOCK.expiring.title })
        .getByRole("listitem"),
    ).toHaveCount(3);
  });
});

test("Ivermectin opens to its two lots, the first to end on top, and to its prices", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const back = () =>
    phone
      .getByRole("button", { name: sw.pageHeader.back, exact: true })
      .click();
  const title = (name: string) =>
    phone.getByRole("heading", { level: 1, name, exact: true });

  await test.step("Meneja logs in on the phone", async () => {
    await phone.goto("/login/");
    await phone.getByLabel(sw.login.password.name).fill(MANAGER_EMAIL);
    // exact: the eye beside the box is labelled "Onyesha nenosiri", which holds the word too (the-shop.ts).
    await phone
      .getByLabel(sw.login.password.password, { exact: true })
      .fill(MANAGER_PASSWORD);
    await phone
      .getByRole("button", { name: sw.login.password.send, exact: true })
      .click();
    await expect(
      phone.getByRole("link", { name: STOCK.title, exact: true }),
    ).toBeVisible();
  });

  const firstDay =
    await test.step("the list says how many bottles, how many lots, and when the first ends", async () => {
      await opensMzigo(phone);
      const line = await findsOnMzigo(phone, "ivermectin", IVERMECTIN);
      await expect(line).toContainText("chupa 28");
      const ends = new RegExp(`bechi 2, ya kwanza inaisha (${DATE})`).exec(
        await line.innerText(),
      )?.[1];
      expect(ends).toBeDefined();
      // On the number, not the name: the whole line opens the product.
      await line.getByText("chupa 28").click({ force: true });
      return ends ?? "";
    });

  await test.step("its page shows each lot, the first to end on top", async () => {
    await expect(title(IVERMECTIN)).toBeVisible();
    const lots = phone
      .getByRole("list", { name: words(STOCK.page.lotsOf, { side: SIDE }) })
      .getByRole("listitem");
    await expect(lots).toHaveCount(LOTS.length);
    for (const [at, lot] of LOTS.entries()) {
      await expect(lots.nth(at)).toContainText(lot.number);
      await expect(lots.nth(at)).toContainText(lot.left);
      await expect(lots.nth(at)).toContainText(new RegExp(`inaisha ${DATE}`));
    }
    // The day the list gave as the first is the top lot's.
    await expect(lots.first()).toContainText(firstDay);
  });

  await test.step("the link at its foot opens its page on Bidhaa, and the arrows lead back to the same search", async () => {
    await phone
      .getByRole("link", { name: STOCK.page.toProduct, exact: true })
      .click();
    await expect(phone).toHaveURL(/\/products\/view\/\?id=/);
    await expect(title(IVERMECTIN)).toBeVisible();
    await back();
    await expect(phone).toHaveURL(/\/stock\/view\/\?id=/);
    await expect(title(IVERMECTIN)).toBeVisible();
    await back();
    await expect(title(STOCK.title)).toBeVisible();
    await expect(
      phone.getByRole("searchbox", { name: STOCK.search }),
    ).toHaveValue("ivermectin");
  });
});
