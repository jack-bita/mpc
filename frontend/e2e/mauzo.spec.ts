// mauzo.spec.ts — the owner's page of sales, end to end (SALE-17): a sale made at the counter is on *Mauzo* once the
// laptop has sent it, in the day's total and in its list, and opens to its price, its seller and how it was paid.
//
//   Asha sells three syringes at 1,000 in cash, and the laptop sends the sale.
//   Meneja, on a phone   Jumla: 3,000 more than before · "Asha · Dawa 3,000" at the top · Mauzo D3-0001
//
// The page's own tests (sales-screen.test.tsx, sale-page.test.tsx) fake the server's answers, and the server's tests
// open no page: only here do the two meet, on a sale that came by the laptop's own push.
//
// The tests share one database, so the day may hold other stories' sales: the total is compared with itself before the
// sale, and the sale is known by its receipt's number, not by its place alone. The syringes are sold in no other story,
// as one that counts a shelf must be the only one to sell from it (findsOnUza, the-shop.ts).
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
  opensUza,
  SIDE,
  test,
  words,
} from "./the-shop";

type PushBatch = components["schemas"]["PushBatchRequest"];
type PushAnswer = components["schemas"]["PushAnswer"];

const PUSH = "/api/sync/v1/push/";
const PULL = "/api/sync/v1/pull/";
// This story's own laptop: the tests share one database, so each pairs its own.
const LAPTOP = "Laptop Jioni";
// From the demo's products (backend/apps/demo/products.py): change both together.
const SYRINGE = "Sindano 10 ml";
const PIECE = "Kipande";
const ONE_COSTS = "1,000";
/** What the three come to, in whole shillings, and as the page writes it. */
const THREE_COST = BigInt(3000);
const THREE_COST_SHOWN = "3,000";

/** "Laptop Jioni: imetuma 12:05", at whatever minute the test runs. */
const SENT_TODAY = new RegExp(
  `^${exactly(words(sw.sales.sent.today, { laptop: LAPTOP, time: "TIME" })).replace("TIME", "\\d{2}:\\d{2}")}$`,
);

/** Opens *Mauzo* from the office's home, on today. */
async function opensMauzo(phone: Page) {
  await phone.goto("/office/");
  await phone.getByRole("link", { name: sw.sales.title, exact: true }).click();
  await expect(
    phone.getByRole("heading", { level: 1, name: sw.sales.title }),
  ).toBeVisible();
}

/** The period's total on the page, "Jumla TSh 8,000", in whole shillings, never a float. */
async function theTotal(phone: Page): Promise<bigint> {
  const total = phone.getByText(
    new RegExp(`^${exactly(sw.sales.total)}\\s*TSh`),
  );
  await expect(total).toBeVisible();
  return BigInt((await total.innerText()).replace(/\D/g, ""));
}

test("a sale made at the counter is on the manager's Mauzo, and opens to its price and its seller", async ({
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
    await test.step("the manager looks at today before the sale", async () => {
      await opensMauzo(phone);
      return theTotal(phone);
    });

  const number =
    await test.step("Asha sells three syringes, and the laptop sends the sale", async () => {
      await firstPull;
      await logsIn(counter, ASHA);
      await opensUza(counter);
      const syringe = await findsOnUza(counter, "sindano", SYRINGE);
      // Each tap adds one more to the sale's one line.
      for (let tap = 0; tap < 3; tap += 1)
        await syringe.getByRole("button", { name: PIECE }).click();
      await counter.getByLabel(sw.sale.cash.given).fill("5000");

      // The push that carries the sale, answered: the server holds it now.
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
      const kept = counter.getByText(KEPT);
      await expect(kept).toBeVisible();
      const { answers } = (await (await taken).json()) as PushAnswer;
      expect(answers.map((answer) => answer.status)).toEqual(["accepted"]);
      const shown = KEPT.exec(await kept.innerText())?.[1];
      expect(shown).toBeDefined();
      return shown ?? "";
    });

  await test.step("the manager's Mauzo has it: in the total, and at the top of the day's list", async () => {
    await opensMauzo(phone);

    await expect(phone.getByText(SENT_TODAY)).toBeVisible();
    expect(await theTotal(phone)).toBe(before + THREE_COST);
    const newest = phone
      .getByRole("list", { name: sw.sales.listLabel })
      .getByRole("listitem")
      .first();
    await expect(newest).toContainText(
      words(sw.sales.who, { by: ASHA.name, side: SIDE }),
    );
    await expect(newest).toContainText(THREE_COST_SHOWN);
    await expect(newest).toContainText(`${SYRINGE}, vipande 3`);
    // On the product's words, not the link's: the whole line opens the sale.
    await newest.getByText(SYRINGE).click({ force: true });
  });

  await test.step("the sale's own page says its number, its price, who sold it and how it was paid", async () => {
    await expect(
      phone.getByRole("heading", {
        level: 1,
        name: words(sw.sales.page.title, { number }),
      }),
    ).toBeVisible();
    await expect(
      phone.getByText(words(sw.sales.page.soldBy, { by: ASHA.name })),
    ).toBeVisible();
    const sold = phone
      .getByRole("list", { name: sw.sales.page.linesLabel })
      .getByRole("listitem");
    await expect(sold).toHaveCount(1);
    await expect(sold).toContainText(
      words(sw.sales.page.product, { product: SYRINGE, unit: PIECE }),
    );
    await expect(sold).toContainText(
      words(sw.sales.page.countAndPrice, { count: "3", price: ONE_COSTS }),
    );
    await expect(
      phone.getByText(
        new RegExp(
          `^${exactly(sw.sales.page.paid.cash)}\\s*TSh.${THREE_COST_SHOWN}$`,
        ),
      ),
    ).toBeVisible();
  });

  await test.step("the back arrow leads to the day it was opened from", async () => {
    await phone
      .getByRole("button", { name: sw.pageHeader.back, exact: true })
      .click();
    await expect(
      phone.getByRole("list", { name: sw.sales.listLabel }),
    ).toBeVisible();
  });
});
