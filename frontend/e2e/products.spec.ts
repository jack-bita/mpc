// products.spec.ts — Bidhaa on the demo, end to end (CAT-3): Meneja opens it on his phone and sees the shop's products
// as boxes; types "kupe" and the server finds the three tick medicines, and only them, through the tag Kupe; types
// "pmba" and gets Pumba ya mahindi, said to come close. Through the real server: the demo seed's products
// (backend/apps/demo/products.py), the search's two passes and its indexes, the route, and the page.
//
// No test changes a product yet (CAT-4 will), so the seed's list is what every test of the shared database
// (the-shop.ts) sees. No other file reads the products.
import sw from "../messages/sw.json";

import {
  expect,
  MANAGER_EMAIL,
  MANAGER_PASSWORD,
  test,
  words,
} from "./the-shop";

const PRODUCTS = sw.products;

/** The seed's tick medicines, each tagged Kupe, A to Z as the list shows them. */
const TICK_MEDICINES = [
  "Amitraz 12.5% 100 ml",
  "Cypermethrin pour-on 500 ml",
  "Ivermectin 1% 50 ml",
];

test("Meneja finds the tick medicines on Bidhaa, and a misspelt pumba too", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  // Each box's title, in the list's order: the page's own heading is its one h1.
  const boxes = phone.getByRole("list").getByRole("heading", { level: 2 });
  const search = phone.getByRole("searchbox", { name: PRODUCTS.search });

  await test.step("Meneja logs in on the phone and opens Bidhaa", async () => {
    await phone.goto("/login/");
    await phone.getByLabel(sw.login.password.name).fill(MANAGER_EMAIL);
    // exact: the eye beside the box is labelled "Onyesha nenosiri", which holds the word too (the-shop.ts).
    await phone
      .getByLabel(sw.login.password.password, { exact: true })
      .fill(MANAGER_PASSWORD);
    await phone
      .getByRole("button", { name: sw.login.password.send, exact: true })
      .click();
    await phone
      .getByRole("link", { name: PRODUCTS.title, exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: PRODUCTS.title, level: 1 }),
    ).toBeVisible();
    // A to Z, the seed's first ones on top, and its bag of pumba with today's price.
    await expect(boxes.first()).toHaveText("Albendazole 2.5% 1 L");
    const pumba = phone.getByRole("listitem").filter({
      has: phone.getByRole("heading", { name: "Pumba ya mahindi" }),
    });
    await expect(pumba).toContainText("Mfuko 50 kg");
    await expect(pumba).toContainText(/TSh\s65,000/);
  });

  await test.step("kupe brings the three tick medicines, and only them", async () => {
    await search.fill("kupe");
    await expect(boxes).toHaveText(TICK_MEDICINES);
    // Kept in the address, so coming back finds it.
    await expect(phone).toHaveURL(/\?q=kupe$/);
    await expect(
      phone.getByText(words(PRODUCTS.close, { typed: "kupe" })),
    ).toHaveCount(0);
  });

  await test.step("pmba brings Pumba ya mahindi, said to come close", async () => {
    await search.fill("pmba");
    await expect(boxes).toHaveText(["Pumba ya mahindi"]);
    await expect(
      phone.getByText(words(PRODUCTS.close, { typed: "pmba" }), {
        exact: true,
      }),
    ).toBeVisible();
  });
});
