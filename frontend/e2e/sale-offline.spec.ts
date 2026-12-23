// sale-offline.spec.ts — stage 5's exit test, end to end (SALE-4, 04 §5): a sale made with no network is kept on the
// laptop through a reload, takes its goods off the shelf on screen at once, and reaches the server once when the
// network is back; then the same sale made online. The whole road of one sale: the Uza screen, the laptop's database,
// the push, the server's posting, and the pull that brings the server's own count back.
//
//   Asha sells a bottle of Amitraz, 8,000, for 10,000 in cash, with the internet down.
//   on the laptop   Mzigo: lita 0 → −(chupa 1), before the server knows; the same after a reload
//   on the server   0 L → −0.1 L, once
//   on the laptop   still −(chupa 1): its own note of the sale went as the server's count came, never both (03 §6.1)
//
// Amitraz, as it tracks no lots: a medicine that does can't be sold before SALE-8. The demo has received no goods yet
// (stage 6), so its counts go below 0, which a shop is allowed (ADR-0010, D10).
//
// Honest limit: as the clock-in's story, the test can't look inside the server's database. It reads the server's word:
// its answer to each push, and the stock it hands a laptop that asks for everything (the bootstrap).
//
// The shop, the people, the two browsers and the joining steps are shared (the-shop.ts).
import type { Page } from "@playwright/test";

import sw from "../messages/sw.json";
import type { components } from "../src/api/schema";

import {
  aLaptopJoins,
  ASHA,
  exactly,
  expect,
  logsIn,
  test,
  words,
} from "./the-shop";

type PushBatch = components["schemas"]["PushBatchRequest"];
type PushAnswer = components["schemas"]["PushAnswer"];
type Bootstrap = components["schemas"]["BootstrapAnswer"];

const PUSH = "/api/sync/v1/push/";
const PULL = "/api/sync/v1/pull/";
const BOOTSTRAP = "/api/sync/v1/bootstrap/";
// This story's own laptop: the tests share one database, so each pairs its own.
const LAPTOP = "Laptop Mauzo";
// From the demo's products (backend/apps/demo/products.py): change both together.
const AMITRAZ = "Amitraz 12.5% 100 ml";
const BOTTLE = "Chupa 100 ml";
/** Its bottle is 0.1 L: 100 thousandths, as a stock total is written with three places. */
const BOTTLE_IN_THOUSANDTHS = BigInt(100);

/** How long a sale may take from the tap to the green line (03 §14). */
const CONFIRM_WITHIN_MS = 300;

/** The sales a busy laptop holds from the last 30 days: a hundred a day (SALE-16). */
const SALES_THIS_MONTH = 3000;

/** Puts `count` sales of the last 30 days in the laptop's own database, as if it had sold them, of the kind the search
 * counts to put what sells often first (often.ts): each save makes that count again, and must not slow the next. Only
 * in `documents`, as sales sent long ago lie: none waits, so the server never hears of them. */
function soldAllMonth(counter: Page, count: number): Promise<void> {
  return counter.evaluate(async (howMany) => {
    const saved = JSON.parse(localStorage.getItem("mpc.device") ?? "null") as {
      device?: { shop?: { id?: string } };
    } | null;
    const shopId = saved?.device?.shop?.id;
    if (shopId === undefined) throw new Error("this laptop has no shop");
    await new Promise<void>((done, failed) => {
      const opening = indexedDB.open(`mpc-shop-${shopId}`);
      opening.onerror = () => failed(opening.error);
      opening.onsuccess = () => {
        const db = opening.result;
        const saving = db.transaction("documents", "readwrite");
        const documents = saving.objectStore("documents");
        const now = Date.now();
        for (let n = 0; n < howMany; n += 1)
          documents.add({
            id: crypto.randomUUID(),
            type: "sale",
            schema_version: 1,
            // One about every 14 minutes, back over 29 days: all inside the month the count reads.
            client_time: new Date(
              now - ((n + 1) * 29 * 24 * 60 * 60 * 1000) / howMany,
            ).toISOString(),
            created_by: crypto.randomUUID(),
            // As heavy as a real sale of three lines (confirm.ts), as reading it back is what costs.
            payload: {
              number: `D9-${String(n + 1).padStart(4, "0")}`,
              rounding_step: "1.00",
              total: "24000.00",
              lines: [0, 1, 2].map(() => ({
                id: crypto.randomUUID(),
                product: crypto.randomUUID(),
                selling_unit: crypto.randomUUID(),
                quantity: "1.000",
                list_price: "8000.00",
                floor_price: null,
                unit_price: "8000.00",
                line_total: "8000.00",
                batch: null,
              })),
              cash: {
                payment_id: crypto.randomUUID(),
                account: crypto.randomUUID(),
                amount: "24000.00",
              },
            },
          });
        saving.oncomplete = () => {
          db.close();
          done();
        };
        saving.onerror = () => failed(saving.error);
      };
    });
  }, count);
}

/** How many rows a drawer of the laptop's own database holds: the PIN checks it keeps (SYNC-10), or the stock notes
 * that wait for the server's count (pending effects). */
function rowsIn(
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

/** Looks Amitraz up on *Uza*: its box in the list, with its stock and its sizes. */
async function findsAmitraz(counter: Page) {
  const search = counter.getByRole("searchbox", { name: sw.sale.find.search });
  await search.fill("amitraz");
  const found = counter.getByRole("listitem", { name: AMITRAZ, exact: true });
  await expect(found).toBeVisible();
  return found;
}

/** From the welcome to *Uza*. */
async function opensUza(counter: Page) {
  await counter.getByRole("link", { name: sw.sale.title, exact: true }).click();
  await expect(
    counter.getByRole("heading", { level: 1, name: sw.sale.title }),
  ).toBeVisible();
}

/** "Mzigo: −(chupa 2)": what the list says once `count` bottles left a shelf that held none. Either minus sign, as
 * the browser's own Swahili numbers choose it (formatStock, src/lib/format.ts). */
const bottlesShort = (count: string) =>
  new RegExp(
    exactly(
      words(sw.sale.find.stock, {
        stock: `MINUS(${words(sw.stock.part, { unit: "chupa", count })})`,
      }),
    ).replace("MINUS", "[-\u2212]"),
  );

/** The green line's first words, the receipt's number caught: "Mauzo yamehifadhiwa · Risiti D3-0001". */
const KEPT = new RegExp(
  exactly(sw.sale.confirm.kept).replace("\\{number\\}", "(D\\d+-\\d{4})"),
);

/** Starts a watch in the page, stopped by the green line: the milliseconds from the next tap or Enter to the line's
 * words on the page. Counted inside the page, so the robot's own time between two steps is no part of it. */
async function timesTheNextConfirm(counter: Page) {
  await counter.evaluate(
    (said) => {
      const page = window as Window & { confirmTook?: Promise<number> };
      page.confirmTook = new Promise((done) => {
        let pressed: number | null = null;
        const press = (event: Event) => {
          if (event instanceof KeyboardEvent && event.key !== "Enter") return;
          pressed ??= performance.now();
        };
        window.addEventListener("click", press, { capture: true });
        window.addEventListener("keydown", press, { capture: true });
        new MutationObserver((_, watch) => {
          if (pressed === null || !document.body.textContent.includes(said))
            return;
          watch.disconnect();
          done(performance.now() - pressed);
        }).observe(document.body, {
          childList: true,
          characterData: true,
          subtree: true,
        });
      });
    },
    sw.sale.confirm.kept.split("{")[0] ?? "",
  );
  return () =>
    counter.evaluate(
      () => (window as Window & { confirmTook?: Promise<number> }).confirmTook,
    );
}

test("a sale made offline reaches the server once, and so does one made online", async ({
  laptop,
  managersPhone,
}) => {
  const counter = await laptop.newPage();
  const phone = await managersPhone.newPage();

  // Every push that carried a sale, with the server's answers, kept as the story goes.
  const pushes: Promise<{ sent: PushBatch; answers: PushAnswer["answers"] }>[] =
    [];
  counter.on("response", (response) => {
    const request = response.request();
    if (
      new URL(response.url()).pathname !== PUSH ||
      request.method() !== "POST" ||
      !response.ok()
    )
      return;
    pushes.push(
      (response.json() as Promise<PushAnswer>).then((answer) => ({
        sent: request.postDataJSON() as PushBatch,
        answers: answer.answers,
      })),
    );
  });
  /** The sales the laptop sent and the server answered, each with its answer: a sale sent twice is here twice. */
  const salesAnswered = async () =>
    (await Promise.all(pushes)).flatMap(({ sent, answers }) =>
      sent.documents
        .filter((document) => document.type === "sale")
        .map((document) => ({
          number: (document.payload as { number?: string }).number,
          status: answers.find((answer) => answer.id === document.id)?.status,
        })),
    );
  /** Amitraz on Dawa's shelf by the server's own count, in thousandths of a litre: whole numbers, never a float. */
  const onTheServer = async (): Promise<bigint> => {
    const answer = await laptop.request.get(BOOTSTRAP);
    expect(answer.ok()).toBe(true);
    const shop = (await answer.json()) as Bootstrap;
    const amitraz = shop.product.find((row) => row.name === AMITRAZ);
    expect(amitraz).toBeDefined();
    return shop.stock_balance
      .filter((row) => row.product === amitraz?.id)
      .reduce(
        (sum, row) => sum + BigInt(row.quantity.replace(".", "")),
        BigInt(0),
      );
  };

  const tiles = counter.getByRole("heading", { name: sw.login.picker.title });
  const kept = counter.getByText(KEPT);
  const cash = counter.getByLabel(sw.sale.cash.given);

  const firstPull = counter.waitForResponse(
    (answer) => new URL(answer.url()).pathname === PULL && answer.ok(),
  );
  await aLaptopJoins(counter, phone, LAPTOP);

  await test.step("Asha logs in once with the network, so the laptop can let her in without it", async () => {
    await firstPull;
    // The app's own copy, the service worker, now looks after the page, so it opens with no network.
    await counter.waitForFunction(
      () => navigator.serviceWorker.controller !== null,
    );
    await logsIn(counter, ASHA);
    // The check is saved after the server's yes, on its own: without it no PIN opens the laptop offline.
    await expect.poll(() => rowsIn(counter, "pin_checks")).toBe(1);
    // A month's sales behind her: every time below is a busy laptop's.
    await soldAllMonth(counter, SALES_THIS_MONTH);
    await opensUza(counter);
    await expect(await findsAmitraz(counter)).toContainText(
      words(sw.sale.find.stock, {
        stock: words(sw.stock.part, { unit: "lita", count: "0" }),
      }),
    );
  });
  const before = await onTheServer();

  const number =
    await test.step("the network goes; she sells a bottle in one tap, and the shelf on screen drops", async () => {
      await laptop.setOffline(true);
      const amitraz = await findsAmitraz(counter);
      await amitraz.getByRole("button", { name: BOTTLE }).click();
      await cash.fill("10000");

      const took = await timesTheNextConfirm(counter);
      await counter
        .getByRole("button", { name: sw.sale.confirm.action, exact: true })
        .click();

      await expect(kept).toBeVisible();
      const milliseconds = await took();
      test.info().annotations.push({
        type: "tap to the green line, offline",
        description: `${milliseconds} ms`,
      });
      expect(milliseconds).toBeLessThan(CONFIRM_WITHIN_MS);
      // 10,000 for 8,000: the change to count out, and an empty sale for the next customer.
      await expect(counter.getByText(/2,000/)).toBeVisible();
      await expect(counter.getByText(sw.sale.lines.empty)).toBeVisible();
      await expect(
        counter.getByRole("searchbox", { name: sw.sale.find.search }),
      ).toBeFocused();
      await expect(await findsAmitraz(counter)).toContainText(
        bottlesShort("1"),
      );
      const shown = KEPT.exec(await kept.innerText())?.[1];
      expect(shown).toMatch(/-0001$/);
      return shown;
    });

  await test.step("a reload keeps it: the PIN again, and the bottle is still off the shelf", async () => {
    await counter.reload();
    await expect(tiles).toBeVisible();
    await logsIn(counter, ASHA);
    await opensUza(counter);

    await expect(await findsAmitraz(counter)).toContainText(bottlesShort("1"));
    expect(await rowsIn(counter, "pending_effects")).toBe(1);
    expect(await salesAnswered()).toEqual([]);
  });

  await test.step("the network is back: the server takes the sale once, and the bottle is counted once", async () => {
    await laptop.setOffline(false);

    // The network's return is a moment of the sync's own (triggers.tsx): nobody presses anything. The push first,
    // then the pull whose cursor passes the sale, which takes the laptop's own note away.
    await expect
      .poll(() => rowsIn(counter, "pending_effects"), { timeout: 20_000 })
      .toBe(0);
    expect(await salesAnswered()).toEqual([{ number, status: "accepted" }]);
    expect(await onTheServer()).toBe(before - BOTTLE_IN_THOUSANDTHS);
    // The server's count is on the laptop now, in place of its own note: 1 bottle, never 2.
    await expect(await findsAmitraz(counter)).toContainText(bottlesShort("1"));
  });

  await test.step("the same sale online, by keyboard: the next number, and the server's count again", async () => {
    const amitraz = await findsAmitraz(counter);
    await amitraz.getByRole("button", { name: BOTTLE }).click();
    await cash.fill("10000");

    const took = await timesTheNextConfirm(counter);
    await cash.press("Enter");

    await expect(kept).toBeVisible();
    const milliseconds = await took();
    test.info().annotations.push({
      type: "Enter to the green line, online",
      description: `${milliseconds} ms`,
    });
    expect(milliseconds).toBeLessThan(CONFIRM_WITHIN_MS);
    const next = KEPT.exec(await kept.innerText())?.[1];
    expect(next).toBe(number?.replace(/-0001$/, "-0002"));

    await expect
      .poll(async () => (await salesAnswered()).length, { timeout: 20_000 })
      .toBe(2);
    await expect
      .poll(() => rowsIn(counter, "pending_effects"), { timeout: 20_000 })
      .toBe(0);
    expect(await salesAnswered()).toEqual([
      { number, status: "accepted" },
      { number: next, status: "accepted" },
    ]);
    expect(await onTheServer()).toBe(
      before - BigInt(2) * BOTTLE_IN_THOUSANDTHS,
    );
    await expect(await findsAmitraz(counter)).toContainText(bottlesShort("2"));
  });
});
