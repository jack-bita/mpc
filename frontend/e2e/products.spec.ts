// products.spec.ts — Bidhaa on the demo, end to end (CAT-3): Meneja opens it on his phone and sees the shop's products
// as boxes; types "kupe" and the server finds the three tick medicines, and only them, through the tag Kupe; types
// "pmba" and gets Pumba ya mahindi, said to come close. Through the real server: the demo seed's products
// (backend/apps/demo/products.py), the search's two passes and its indexes, the route, and the page.
//
// And Bidhaa mpya (CAT-4): Meneja taps Ongeza, adds Mtama mwekundu on Vyakula with two vipimo and a Lebo from the seed's,
// lands on its own page with the line that says so, and finds it on Bidhaa. Through the real server: the form's one
// Hifadhi, add_product_with_units, the tags' route, and the product's route.
//
// The add runs after the search, in this file, so the seed's list is what the search sees; the tests share one database
// (the-shop.ts), and no other file reads the products. Its name keeps clear of both searches: nothing in "Mtama
// mwekundu" holds "kupe", nor comes close to "pmba", and it sorts after the list's first box.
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

test("Meneja adds Mtama mwekundu with two vipimo, lands on its page, and finds it on Bidhaa", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const form = PRODUCTS.form;
  // "Kipimo 2": the words helper takes text, as the sentence is written.
  const kipimo = (number: number) =>
    phone.getByRole("group", {
      name: words(form.unit.title, { number: String(number) }),
    });

  await test.step("Meneja logs in on the phone and taps Ongeza on Bidhaa", async () => {
    await phone.goto("/login/");
    await phone.getByLabel(sw.login.password.name).fill(MANAGER_EMAIL);
    await phone
      .getByLabel(sw.login.password.password, { exact: true })
      .fill(MANAGER_PASSWORD);
    await phone
      .getByRole("button", { name: sw.login.password.send, exact: true })
      .click();
    await phone
      .getByRole("link", { name: PRODUCTS.title, exact: true })
      .click();
    await phone.getByRole("link", { name: PRODUCTS.add, exact: true }).click();
    await expect(
      phone.getByRole("heading", { name: PRODUCTS.newTitle, level: 1 }),
    ).toBeVisible();
  });

  await test.step("types the product, ticks Vyakula, kg and the seed's Kuku", async () => {
    await phone.getByLabel(form.name, { exact: true }).fill("Mtama mwekundu");
    await phone
      .getByLabel(form.otherNames, { exact: true })
      .fill("mtama, sorghum");
    // The words of each row, not its box: the row is what a finger taps.
    await phone
      .getByRole("group", { name: form.sides })
      .getByText("Vyakula", { exact: true })
      .click();
    await phone
      .getByRole("radiogroup", { name: form.baseUnit })
      .getByText(PRODUCTS.units.kg, { exact: true })
      .click();
    // The shop's own tags, from the server: Kuku is the seed's (backend/apps/demo/products.py).
    await phone
      .getByRole("group", { name: PRODUCTS.tagGroups.animal })
      .getByText("Kuku", { exact: true })
      .click();
  });

  await test.step("types a bag at 30,000 and a weighed kilo at 1,300", async () => {
    const bag = kipimo(1);
    await bag.getByLabel(form.unit.name, { exact: true }).fill("Mfuko 25 kg");
    await bag.getByLabel(form.unit.wordOne, { exact: true }).fill("mfuko");
    await bag.getByLabel(form.unit.wordMany, { exact: true }).fill("mifuko");
    const sizeLabel = words(form.unit.factor, { unit: PRODUCTS.units.kg });
    await bag.getByLabel(sizeLabel, { exact: true }).fill("25");
    await bag.getByLabel(form.unit.retail, { exact: true }).fill("30,000");
    await bag.getByLabel(form.unit.jumla, { exact: true }).fill("28,500");
    await phone
      .getByRole("button", { name: form.addUnit, exact: true })
      .click();
    const kilo = kipimo(2);
    await kilo.getByLabel(form.unit.name, { exact: true }).fill("Kilo");
    await kilo.getByLabel(form.unit.wordOne, { exact: true }).fill("kilo");
    await kilo.getByLabel(form.unit.wordMany, { exact: true }).fill("kilo");
    await kilo.getByLabel(sizeLabel, { exact: true }).fill("1");
    await kilo.getByText(form.unit.weighed, { exact: true }).click();
    await kilo.getByLabel(form.unit.retail, { exact: true }).fill("1300");
  });

  await test.step("one Hifadhi lands on its page, with the line, its Lebo and both vipimo", async () => {
    await phone.getByRole("button", { name: form.save, exact: true }).click();
    await expect(
      phone.getByRole("heading", { name: "Mtama mwekundu", level: 1 }),
    ).toBeVisible();
    await expect(
      phone.getByText(words(PRODUCTS.added, { name: "Mtama mwekundu" })),
    ).toBeVisible();
    await expect(phone).toHaveURL(/\/products\/view\/\?id=/);
    const details = phone.getByRole("region", { name: PRODUCTS.page.details });
    await expect(details).toContainText("Vyakula");
    await expect(details).toContainText("Kuku");
    const units = phone
      .getByRole("region", { name: PRODUCTS.page.units })
      .getByRole("listitem");
    // The default first; jumla only where it was typed; whole shillings.
    await expect(units).toHaveCount(2);
    await expect(units.nth(0)).toContainText("Mfuko 25 kg");
    await expect(units.nth(0)).toContainText(/TSh\s30,000/);
    await expect(units.nth(0)).toContainText(
      words(PRODUCTS.page.jumla, { amount: "28,500" }),
    );
    await expect(units.nth(1)).toContainText("Kilo");
    await expect(units.nth(1)).toContainText(/TSh\s1,300/);
  });

  await test.step("the arrow leads to Bidhaa, never back into the form, and the search finds it", async () => {
    await phone.getByRole("button", { name: sw.pageHeader.back }).click();
    await expect(
      phone.getByRole("heading", { name: PRODUCTS.title, level: 1 }),
    ).toBeVisible();
    await phone.getByRole("searchbox", { name: PRODUCTS.search }).fill("mtama");
    await expect(
      phone.getByRole("list").getByRole("heading", { level: 2 }),
    ).toHaveText(["Mtama mwekundu"]);
  });
});
