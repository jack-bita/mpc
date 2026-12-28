// expiring.spec.ts — what expires soon, end to end (STK-11): Meneja opens *Mzigo*, whose button says how many batches are
// near their date, and reads them, the first to go on top.
//
//   Zinazokaribia kuisha muda: 3
//     Albendazole 2.5% 1 L          chupa 3     bechi ALB-002    expired a week ago
//     Ivermectin 1% 50 ml           chupa 8     bechi IVM-014    25 days left
//     Chanjo ya kideri, dozi 100    chupa 20    bechi KDR-118    80 days left
//
// The page's own tests (features/stock/expiring-page.test.tsx) fake the server's answer, and the server's tests open no
// page: only here do the demo's goods, the owner's rule of 90 days, the route and the page meet.
//
// It only reads, so it can run against the live demo too, on the morning after it was made as well: the dates count from
// the day the demo was made, and the days left from today, which past midnight is a day later. The batches are safe from
// every other story: nobody can sell a product that tracks them before SALE-8. That the demo has just these three near
// their date is its seed's own promise (backend/apps/demo/goods.py): change both together. How a seller gets to *Mzigo*
// is mzigo.spec.ts's.
import sw from "../messages/sw.json";
import type { components } from "../src/api/schema";

import {
  asShown,
  daysAfter,
  expect,
  MANAGER_EMAIL,
  MANAGER_PASSWORD,
  SIDE,
  test,
  words,
} from "./the-shop";

type ExpiringAnswer = components["schemas"]["ExpiringAnswer"];

const STOCK = sw.stockPage;
const EXPIRING = "/api/v1/inventory/stock/expiring/";
const IVERMECTIN = "Ivermectin 1% 50 ml";
// Each batch by the day the demo was made: `ends`, how many days after it, below 0 for one already over.
const BATCHES = [
  { name: "Albendazole 2.5% 1 L", left: "chupa 3", lot: "ALB-002", ends: -7 },
  { name: IVERMECTIN, left: "chupa 8", lot: "IVM-014", ends: 25 },
  {
    name: "Chanjo ya kideri, dozi 100",
    left: "chupa 20",
    lot: "KDR-118",
    ends: 80,
  },
] as const;

test("Meneja's Mzigo says three batches expire soon, and lists them, the first to go on top", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const title = (name: string) =>
    phone.getByRole("heading", { level: 1, name, exact: true });
  const back = () =>
    phone
      .getByRole("button", { name: sw.pageHeader.back, exact: true })
      .click();
  const lines = phone
    .getByRole("list", { name: STOCK.expiring.title })
    .getByRole("listitem");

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
  });

  const { today, made } =
    await test.step("Mzigo's button says 3, and opens the list", async () => {
      // The shop's own today, as the server says it: this computer may be on another day. And the day the demo was made,
      // from the first lot's date: usually today, but the day before for a demo not yet made again since midnight.
      const told = phone.waitForResponse(
        (answer) => new URL(answer.url()).pathname === EXPIRING && answer.ok(),
      );
      await phone.getByRole("link", { name: STOCK.title, exact: true }).click();
      await expect(title(STOCK.title)).toBeVisible();
      await phone
        .getByRole("link", {
          name: `${STOCK.expiring.title}: ${BATCHES.length}`,
          exact: true,
        })
        .click();
      await expect(title(STOCK.expiring.title)).toBeVisible();
      const answer = (await (await told).json()) as ExpiringAnswer;
      const first = answer.rows[0]?.expiry_date ?? "";
      expect(first).not.toBe("");
      const made = daysAfter(first, -BATCHES[0].ends);
      // Never a demo of days ago, nor one of tomorrow: a wrong date on the first lot would otherwise pass unseen.
      expect([answer.today, daysAfter(answer.today, -1)]).toContain(made);
      return { today: answer.today, made };
    });

  await test.step("each batch says what is left, its side and its date, the nearest on top", async () => {
    await expect(lines).toHaveCount(BATCHES.length);
    for (const [at, batch] of BATCHES.entries()) {
      const line = lines.nth(at);
      const ends = daysAfter(made, batch.ends);
      const day = asShown(ends);
      const daysLeft = batch.ends - (made === today ? 0 : 1);
      await expect(
        line.getByRole("link", { name: batch.name, exact: true }),
      ).toBeVisible();
      await expect(line).toContainText(batch.left);
      await expect(line).toContainText(
        words(STOCK.expiring.lot, { number: batch.lot, side: SIDE }),
      );
      await expect(line).toContainText(
        daysLeft < 0
          ? `muda umeisha tangu ${day}`
          : `inaisha ${day} · siku ${daysLeft} zimebaki`,
      );
    }
  });

  await test.step("a tap on Ivermectin's number opens its page, and the arrows lead back to Mzigo", async () => {
    // On the number, not the name: the whole line opens the product.
    await lines.nth(1).getByText("chupa 8").click({ force: true });
    await expect(title(IVERMECTIN)).toBeVisible();
    await back();
    await expect(title(STOCK.expiring.title)).toBeVisible();
    await expect(lines).toHaveCount(BATCHES.length);
    await back();
    await expect(title(STOCK.title)).toBeVisible();
  });
});
