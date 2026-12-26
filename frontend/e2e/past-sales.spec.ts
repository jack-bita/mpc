// past-sales.spec.ts — what the demo sold before today, end to end (DATA-9): Meneja opens Mauzo on his phone, picks the
// month, goes back to last month, which the demo always holds whole, and reads a row for each of its working days; then
// opens its last day, and that day's newest sale.
//
//   ‹ Novemba 2026 ›                   ‹ Jumatatu 30/11 ›                 Mauzo F2-0125
//   Jumla           TSh 8,806,475      Jumla           TSh 146,825        Ameuza: Baraka
//   Jumatatu 30/11  mauzo 7  146,825   18:03  Baraka · Vyakula  33,600    Pumba ya mahindi · Kilo
//   Jumamosi 28/11  …                  16:05  Asha · Dawa        9,000    11.5 × 1,400      16,100 …
//
// The seed's tests prove which sales it makes, and the page's own tests fake the server's answers: only here is the
// demo's past read on the page a visitor opens, from the sales its two laptops pushed.
//
// The sums are checked as the owner would with a calculator: the sides and the rows both add up to Jumla, a day's sales
// to its row, and a sale's lines to what was paid. No amount is typed here, as each month's sales are its own.
//
// It never reads the clock of the machine it runs on: the page says which month it is. Every other test sells today, so
// none adds to last month, and nothing here is saved. A run that starts its container before midnight in Arusha on a
// month's last day and reaches this test after it finds that day with no sales, as the seed sells nothing on its own
// day: rare, and run again (whole-month.spec.ts).
import type { Locator } from "@playwright/test";

import sw from "../messages/sw.json";

import {
  exactly,
  expect,
  MANAGER_EMAIL,
  MANAGER_PASSWORD,
  opensMauzo,
  shaped,
  test,
  theTotal,
  words,
} from "./the-shop";

const SALES = sw.sales;
const MONTH = sw.attendanceMonth;

// The demo's sides, and the laptop that sold on each, as its receipts name it: the side's letter, then the laptop's
// number in the shop (DEMO_LAPTOPS, backend/apps/demo/services.py): change both together.
const LAPTOP_OF: Record<string, string> = { Dawa: "D1", Vyakula: "F2" };
// Who sells on each side: its own seller, or Meneja while they are away (backend/apps/demo/past_sales.py).
const SELLERS_OF: Record<string, string[]> = {
  Dawa: ["Asha", "Meneja"],
  Vyakula: ["Baraka", "Meneja"],
};

// "mauzo 8", in the book's words: "mauzo {count, number}".
const COUNT = `${exactly(SALES.count.split("{")[0] ?? "")}([\\d,]+)`;
// An amount in whole shillings, as the page writes it, with or without its TSh: a space of any kind after it.
const AMOUNT = "(?:TSh\\s)?([\\d,]+)";

/** "312,000" → 312000, exact, never a float. */
function whole(figures: string | undefined): bigint {
  return BigInt((figures ?? "").replaceAll(",", ""));
}

function sum(amounts: bigint[]): bigint {
  return amounts.reduce((total, each) => total + each, BigInt(0));
}

/** What each line of a list says, cut by `shape`: the whole line must be of it, so a line that says something else
 * fails here, with its words. */
async function read(lines: Locator, shape: RegExp): Promise<string[][]> {
  return (await lines.allInnerTexts()).map((line) => {
    expect(line.trim()).toMatch(shape);
    return (shape.exec(line.trim()) ?? []).slice(1);
  });
}

/** The working days of a month, the newest first, as Mauzo names them: "Jumatatu 30/11", with the year where it isn't
 * this one's. The shop closes on Sundays, and the demo's closed days are all still to come. In UTC, as daysAfter. */
function workingDays(month: string, year: string, thisYear: string): string[] {
  const days: string[] = [];
  const day = new Date(`${year}-${month}-01T00:00:00Z`);
  while (day.toISOString().slice(5, 7) === month) {
    const weekday = String(day.getUTCDay()) as keyof typeof MONTH.weekdays;
    const date = `${day.toISOString().slice(8, 10)}/${month}`;
    if (weekday !== "0")
      days.unshift(
        words(MONTH.day, {
          weekday: MONTH.weekdays[weekday],
          date: year === thisYear ? date : `${date}/${year}`,
        }),
      );
    day.setUTCDate(day.getUTCDate() + 1);
  }
  return days;
}

test("Meneja opens last month on the demo's Mauzo, then a day, then a sale", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const shownPeriod = phone
    .getByRole("navigation", { name: SALES.choose.title })
    .getByRole("heading", { level: 2 });
  const days = phone
    .getByRole("list", { name: SALES.daysLabel })
    .getByRole("listitem");
  const daysSales = phone
    .getByRole("list", { name: SALES.listLabel })
    .getByRole("listitem");
  const back = phone.getByRole("button", {
    name: sw.pageHeader.back,
    exact: true,
  });
  // "Novemba 2026", whatever month the test runs in.
  const aMonth = shaped(MONTH.monthTitle, "\\S+");

  await test.step("Meneja logs in on the phone and opens Mauzo", async () => {
    await phone.goto("/login/");
    await phone.getByLabel(sw.login.password.name).fill(MANAGER_EMAIL);
    // exact: the eye beside the box is labelled "Onyesha nenosiri", which holds the word too (the-shop.ts).
    await phone
      .getByLabel(sw.login.password.password, { exact: true })
      .fill(MANAGER_PASSWORD);
    await phone
      .getByRole("button", { name: sw.login.password.send, exact: true })
      .click();
    await phone.getByRole("link", { name: SALES.title, exact: true }).waitFor();
    await opensMauzo(phone);
  });

  const lastMonth =
    await test.step("he picks the month, and goes back to last month", async () => {
      await shownPeriod.getByRole("button").click();
      const sheet = phone.getByRole("dialog", { name: SALES.choose.title });
      await sheet
        .getByRole("radio", { name: SALES.choose.kind.month, exact: true })
        .click();
      await sheet
        .getByRole("button", { name: SALES.choose.show, exact: true })
        .click();
      await expect(shownPeriod).toHaveText(aMonth);
      const thisMonth = await shownPeriod.innerText();
      await phone
        .getByRole("button", { name: SALES.before.month, exact: true })
        .click();
      await expect(shownPeriod).not.toHaveText(thisMonth);
      await expect(shownPeriod).toHaveText(aMonth);
      return { thisMonth, name: await shownPeriod.innerText() };
    });

  const newest =
    await test.step("last month has a row for each working day, and the rows and the sides add up to Jumla", async () => {
      const [name, year] = lastMonth.name.split(" ");
      const month = Object.entries(MONTH.monthNames).find(
        ([, each]) => each === name,
      )?.[0];
      const thisYear = lastMonth.thisMonth.split(" ")[1];
      await expect(days.getByRole("link")).toHaveText(
        workingDays(month ?? "", year ?? "", thisYear ?? ""),
      );

      const total = await theTotal(phone);
      const rows = await read(
        days,
        new RegExp(`^(.+?)\\s+${COUNT}\\s+${AMOUNT}$`),
      );
      expect(sum(rows.map(([, , sold]) => whole(sold)))).toBe(total);
      const sides = await read(
        phone
          .getByRole("list", { name: SALES.sidesLabel })
          .getByRole("listitem"),
        new RegExp(`^(.+?)\\s+${COUNT}\\s+${AMOUNT}$`),
      );
      expect(sides.map(([side]) => side)).toEqual(Object.keys(LAPTOP_OF));
      expect(sum(sides.map(([, , sold]) => whole(sold)))).toBe(total);
      expect(sum(sides.map(([, count]) => whole(count)))).toBe(
        sum(rows.map(([, count]) => whole(count))),
      );
      const [day, count, sold] = rows[0] ?? [];
      return { day: day ?? "", count: Number(count), sold: whole(sold) };
    });

  const sale =
    await test.step("its last day lists the row's sales, each by someone who sells there", async () => {
      await days.getByRole("link", { name: newest.day, exact: true }).click();
      await expect(shownPeriod).toHaveText(newest.day);
      await expect(daysSales).toHaveCount(newest.count);
      expect(await theTotal(phone)).toBe(newest.sold);
      // "17:42 Baraka · Vyakula 65,000", then what was sold, a line each.
      const sales = await read(
        daysSales,
        new RegExp(`^(\\d{2}:\\d{2})\\s+(\\S+) · (\\S+)\\s+${AMOUNT}\\n[^]+$`),
      );
      expect(sum(sales.map(([, , , sold]) => whole(sold)))).toBe(newest.sold);
      for (const [, by, side] of sales)
        expect(SELLERS_OF[side ?? ""]).toContain(by);
      const times = sales.map(([time]) => time ?? "");
      expect(times).toEqual([...times].sort().reverse());
      const [, by, side, sold] = sales[0] ?? [];
      return { by: by ?? "", side: side ?? "", sold: whole(sold) };
    });

  await test.step("its newest sale says its number, who sold it, each price and how it was paid", async () => {
    await daysSales.first().getByRole("link").click();
    // A receipt of the laptop on that side, "F2-0118".
    await expect(phone.getByRole("heading", { level: 1 })).toHaveText(
      shaped(SALES.page.title, `${LAPTOP_OF[sale.side] ?? "?"}-\\d{4}`),
    );
    await expect(
      phone.getByText(words(SALES.page.soldBy, { by: sale.by }), {
        exact: true,
      }),
    ).toBeVisible();
    expect(await theTotal(phone)).toBe(sale.sold);
    // "Pumba · Mfuko", then "1 × 65,000  65,000".
    const lines = await read(
      phone
        .getByRole("list", { name: SALES.page.linesLabel })
        .getByRole("listitem"),
      new RegExp(`^(.+ · .+)\\n\\s*([\\d.,]+) × ([\\d,]+)\\s+${AMOUNT}$`),
    );
    expect(sum(lines.map(([, , , sold]) => whole(sold)))).toBe(sale.sold);
    const cash = phone.locator("p").filter({ hasText: SALES.page.paid.cash });
    expect(whole((await cash.innerText()).replace(/[^\d,]/g, ""))).toBe(
      sale.sold,
    );
  });

  await test.step("the back arrow leads to the day, then to the month", async () => {
    await back.click();
    await expect(shownPeriod).toHaveText(newest.day);
    await expect(daysSales).toHaveCount(newest.count);
    await back.click();
    await expect(shownPeriod).toHaveText(lastMonth.name);
    await expect(days.first()).toContainText(newest.day);
  });
});
