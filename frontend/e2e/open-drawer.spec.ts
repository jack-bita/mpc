// open-drawer.spec.ts — the start of a drawer's day, end to end (CASH-1): the morning's cash counted and typed on the
// shop's laptop with no network, kept through a reload, *Uza* selling without asking again, and both reaching the server
// once the network is back, the opening first.
//
//   Baraka counts 23,500 in Vyakula's drawer with the internet down, then sells a kilo of dagaa for 3,500 in cash.
//   on the laptop   Droo ya Vyakula imefunguliwa · Leo saa 07:12 asubuhi · Baraka · TSh 23,500
//   on the server   the drawer's day, opened by Baraka with 23,500, which any laptop of the shop is sent
//
// On Vyakula, where no other story has a laptop: the tests share one database, and a drawer is opened once a day, so on
// Dawa whichever story sold first has opened it already (opensUza, the-shop.ts).
//
// Honest limit: as the offline sale's story, the test can't look inside the server's database. It reads the server's
// word: its answer to each record, and the days it hands a laptop that asks for everything (the bootstrap).
import sw from "../messages/sw.json";
import type { components } from "../src/api/schema";

import {
  aLaptopJoins,
  BARAKA,
  drawerButton,
  expect,
  findsOnUza,
  KEPT,
  logsIn,
  opensTheDrawer,
  OTHER_SIDE,
  rowsIn,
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
const LAPTOP = "Laptop Asubuhi";
// From the demo's products (backend/apps/demo/products.py): change both together.
const DAGAA = "Dagaa wa kuku";
const KILO = "Kilo";
/** What he counts, as he types it, as the page writes it, and as the server sends it (rule 3). */
const COUNTED = "23500";
const COUNTED_SHOWN = "23,500";
const COUNTED_SENT = "23500.00";

test("the morning's drawer opened offline reaches the server once, before the first sale", async ({
  laptop,
  managersPhone,
}) => {
  const counter = await laptop.newPage();
  const phone = await managersPhone.newPage();

  // Every push of the laptop's that the server answered, kept as the story goes.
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
  /** Each record the server answered, in the order it was sent, with its answer: one sent twice is here twice. */
  const recordsAnswered = async () =>
    (await Promise.all(pushes)).flatMap(({ sent, answers }) =>
      sent.documents.map((document) => {
        const answer = answers.find((each) => each.id === document.id);
        return {
          type: document.type,
          status: answer?.status,
          flags: answer?.flags.length,
        };
      }),
    );

  const search = counter.getByRole("searchbox", { name: sw.sale.find.search });
  const closed = counter.getByText(
    words(sw.drawer.closed, { side: OTHER_SIDE }),
  );
  const opened = counter.getByText(
    words(sw.drawer.opened, { side: OTHER_SIDE }),
  );
  /** "Leo saa 07:12 asubuhi · Baraka · TSh 23,500", at whatever minute the test runs. */
  const openedByBaraka = counter
    .getByText(BARAKA.name)
    .filter({ hasText: COUNTED_SHOWN });
  const goesToDroo = async () => {
    await counter
      .getByRole("link", { name: sw.drawer.title, exact: true })
      .click();
    await expect(
      counter.getByRole("heading", { level: 1, name: sw.drawer.title }),
    ).toBeVisible();
  };

  const firstPull = counter.waitForResponse(
    (answer) => new URL(answer.url()).pathname === PULL && answer.ok(),
  );
  await aLaptopJoins(counter, phone, LAPTOP, OTHER_SIDE);

  await test.step("Baraka logs in once with the network, so the laptop can let him in without it", async () => {
    await firstPull;
    // The app's own copy, the service worker, now looks after the page, so it opens with no network.
    await counter.waitForFunction(
      () => navigator.serviceWorker.controller !== null,
    );
    await logsIn(counter, BARAKA);
    // The check is saved after the server's yes, on its own: without it no PIN opens the laptop offline.
    await expect.poll(() => rowsIn(counter, "pin_checks")).toBe(1);
  });

  await test.step("the network goes; he counts the drawer, and opens it with 23,500", async () => {
    await laptop.setOffline(true);
    await goesToDroo();
    await expect(closed).toBeVisible();

    await opensTheDrawer(counter, COUNTED);

    await expect(opened).toBeVisible();
    await expect(openedByBaraka).toBeVisible();
    await expect(drawerButton(counter)).toHaveCount(0);
  });

  await test.step("a reload keeps it: the PIN again, and the drawer is still open", async () => {
    await counter.reload();
    await logsIn(counter, BARAKA);
    await goesToDroo();
    await expect(opened).toBeVisible();
    await expect(openedByBaraka).toBeVisible();
    await counter
      .getByRole("button", { name: sw.pageHeader.back, exact: true })
      .click();
  });

  await test.step("Uza sells without asking for the drawer, still with no network", async () => {
    // Not by opensUza, which would open a closed drawer and hide that the laptop forgot it.
    await counter
      .getByRole("link", { name: sw.sale.title, exact: true })
      .click();
    await expect(search.or(drawerButton(counter))).toBeVisible();
    await expect(drawerButton(counter)).toHaveCount(0);

    const dagaa = await findsOnUza(counter, "dagaa", DAGAA);
    await dagaa.getByRole("button", { name: KILO }).click();
    await counter.getByLabel(sw.sale.cash.given).fill("5000");
    await counter
      .getByRole("button", { name: sw.sale.confirm.action, exact: true })
      .click();
    await expect(counter.getByText(KEPT)).toBeVisible();
    // Nothing has left the laptop yet.
    expect(await recordsAnswered()).toEqual([]);
  });

  await test.step("the network is back: the server takes the opening, then the sale, each once", async () => {
    await laptop.setOffline(false);

    // The network's return is a moment of the sync's own (triggers.tsx): nobody presses anything.
    await expect
      .poll(async () => (await recordsAnswered()).length, { timeout: 20_000 })
      .toBe(2);
    expect(await recordsAnswered()).toEqual([
      { type: "drawer_opening", status: "accepted", flags: 0 },
      { type: "sale", status: "accepted", flags: 0 },
    ]);
  });

  await test.step("the server hands the drawer's day to every laptop: whose, how much, and today's", async () => {
    const answer = await laptop.request.get(BOOTSTRAP);
    expect(answer.ok()).toBe(true);
    const shop = (await answer.json()) as Bootstrap;
    const baraka = shop.staff.find((row) => row.display_name === BARAKA.name);
    expect(baraka).toBeDefined();
    // The past days' openings are the demo seed's, and are sent too, until an evening count closes them (CASH-3).
    const his = shop.drawer_session.filter(
      (day) =>
        day.opened_by === baraka?.id && day.opening_cash === COUNTED_SENT,
    );
    const latest = shop.drawer_session
      .map((day) => day.business_date)
      .toSorted()
      .at(-1);
    expect(his.map((day) => day.business_date)).toContain(latest);
  });
});
