// products.spec.ts — Bidhaa on the demo, end to end (CAT-3): Meneja opens it on his phone and sees the shop's products
// as boxes; types "kupe" and the server finds the three tick medicines, and only them, through the tag Kupe; types
// "pmba" and gets Pumba ya mahindi, said to come close. Through the real server: the demo seed's products
// (backend/apps/demo/products.py), the search's two passes and its indexes, the route, and the page.
//
// And Bidhaa mpya (CAT-4): Meneja taps Ongeza, adds Mtama mwekundu on Vyakula with two vipimo and a Lebo from the seed's,
// lands on its own page with the line that says so, and finds it on Bidhaa. Through the real server: the form's one
// Hifadhi, add_product_with_units, the tags' route, and the product's route.
//
// And Badilisha, Acha kuuza and Rudisha (CAT-9): Meneja renames Mtama mwekundu, which the add made, stops selling it,
// finds it on Zisizouzwa tena, and brings it back, each on its page, with its line; and the seed's Pumba ya mahindi
// refuses Acha kuuza, as the demo keeps the seed's products as made (demo.products_fixed; Jack: A). Through the real
// server: change_product by the version, archive_product and bring_back_product with why, the stopped list, and the
// demo's sign, which the browser tests run with (compose.e2e.yml).
//
// And the vipimo and the sides (CAT-11): on Mtama mwekundu safi, Meneja adds Nusu kilo with its price in one Sheet,
// makes it the counter's first pick, and puts the product on Dawa with its shelf; and the seed's Pumba ya mahindi
// refuses Weka upande, as the demo keeps the seed's sides as made. Through the real server: add_unit_with_price,
// make_default_unit by the version, put_on_side, both routes' answers (the page), and the demo's sign.
//
// And the prices (CAT-5): on the seed's Pumba ya mahindi, Meneja raises the bag in Badilisha bei; from today the demo
// refuses it beside Kuanzia lini, as every visitor today must meet the seed's prices (demo.prices_from_tomorrow); from
// tomorrow it saves, and shows under the bag while today's stays. Then its first buying price from tomorrow on Bei ya
// kununua, which Meneja sees, as a manager holds cost.view; and both on Historia ya bei, with the seed's own rows said
// to be Mfumo's. Through the real server: change_prices and set_cost, both routes' answers (the page), the two
// histories' routes and their order, and the demo's sign.
//
// And the shop's Lebo (CAT-10): from Bidhaa, Meneja opens Lebo za duka, adds Nguruwe in Mnyama with what customers say,
// changes those words, and finds it on Bidhaa mpya's form; and the seed's Kupe refuses Badilisha, as the demo keeps the
// seed's Lebo as made (demo.tags_fixed). Through the real server: add_tag, change_tag by the version, the tags' route
// and its may_ answers, and the demo's sign. Last, so no earlier test meets a lebo the seed has not; no product carries
// Nguruwe, so neither search above finds it.
//
// And the photo (CAT-8): the seed's Pumba ya mahindi shows its drawn photo, small, on its box, and on its page's Picha
// card; a product the seed drew none for shows none. Through the real server: picture_the_products, the photo kept in
// the demo's database (DatabaseStorage), the product's own photo route, by the photo's id, which the browser may keep,
// and the box's lazy load in a real Chromium.
//
// The add runs after the search, the change after the add, and the vipimo after the change, in this file, so the seed's list is what the search
// sees; the tests share one database (the-shop.ts), and no other file reads the products. Its name keeps clear of
// both searches: nothing in "Mtama mwekundu" holds "kupe", nor comes close to "pmba", and it sorts after the list's
// first box.
import sw from "../messages/sw.json";

import {
  asShown,
  daysAfter,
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

test("Pumba's drawn photo shows on its box on Bidhaa and on its page", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const box = (name: string) =>
    phone.getByRole("listitem").filter({
      has: phone.getByRole("heading", { name }),
    });
  /** Whether a picture has arrived and been drawn: a broken or missing one has no width. */
  const drawnWidth = (picture: ReturnType<typeof phone.locator>) =>
    picture.evaluate((element: HTMLImageElement) =>
      element.complete ? element.naturalWidth : 0,
    );

  await test.step("Meneja logs in on the phone and opens Bidhaa", async () => {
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
    await expect(
      phone.getByRole("heading", { name: PRODUCTS.title, level: 1 }),
    ).toBeVisible();
  });

  await test.step("Pumba's box shows its photo, which the browser may keep; Albendazole's shows none", async () => {
    const pumba = box("Pumba ya mahindi");
    const picture = pumba.locator("img");
    // Lazy: asked for only as its box comes into view on the phone's screen.
    await expect(picture).toHaveAttribute("loading", "lazy");
    await pumba.scrollIntoViewIfNeeded();
    // The drawing, 800 pixels across, drawn in its small square.
    await expect.poll(() => drawnWidth(picture)).toBe(800);
    // From the product's own route, by the photo's id: asked again with the same login, the answer says this browser
    // may keep it a year, as no person's data, and its bytes never change under that id.
    // The browser gives the picture's whole address; its path and its query are what the page wrote.
    const address = new URL(
      await picture.evaluate((element: HTMLImageElement) => element.src),
    );
    expect(address.pathname).toMatch(
      /^\/api\/v1\/catalog\/products\/[^/]+\/photo\/$/,
    );
    expect(address.searchParams.get("photo")).toBeTruthy();
    const answer = await phone.context().request.get(address.href);
    expect(answer.status()).toBe(200);
    expect(answer.headers()["cache-control"]).toBe(
      "private, max-age=31536000, immutable",
    );
    await expect(box("Albendazole 2.5% 1 L").locator("img")).toHaveCount(0);
  });

  await test.step("Pumba's page shows the same photo in its Picha card", async () => {
    await box("Pumba ya mahindi")
      .getByRole("link", { name: "Pumba ya mahindi" })
      .click();
    const card = phone.getByRole("region", { name: sw.photos.title });
    const photo = card.getByRole("img", {
      name: words(sw.photos.alt, { name: "Pumba ya mahindi" }),
    });
    await expect(photo).toBeVisible();
    await expect.poll(() => drawnWidth(photo)).toBe(800);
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

test("Meneja renames Mtama mwekundu, stops selling it, and brings it back; the seed's Pumba stays", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const sheet = phone.getByRole("dialog");

  await test.step("Meneja logs in on the phone and opens Mtama mwekundu from Bidhaa", async () => {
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
    await phone.getByRole("searchbox", { name: PRODUCTS.search }).fill("mtama");
    // Once the search has settled into the address, as below (Ongeza kipimo's test).
    await expect(phone).toHaveURL(/\?q=mtama$/);
    await phone
      .getByRole("link", { name: "Mtama mwekundu", exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: "Mtama mwekundu", level: 1 }),
    ).toBeVisible();
  });

  await test.step("Badilisha renames it and ticks prescription, and lands back on its page with the line", async () => {
    await phone
      .getByRole("link", { name: PRODUCTS.change, exact: true })
      .click();
    await expect(
      phone.getByRole("heading", {
        name: words(PRODUCTS.edit.title, { name: "Mtama mwekundu" }),
        level: 1,
      }),
    ).toBeVisible();
    // Its kipimo count in kg: the base unit is said, not offered.
    await expect(
      phone.getByText(
        words(PRODUCTS.edit.baseUnitFixed, { unit: PRODUCTS.units.kg }),
      ),
    ).toBeVisible();
    await phone
      .getByLabel(PRODUCTS.form.name, { exact: true })
      .fill("Mtama mwekundu safi");
    await phone.getByText(PRODUCTS.form.prescription, { exact: true }).click();
    await phone
      .getByRole("button", { name: PRODUCTS.form.save, exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: "Mtama mwekundu safi", level: 1 }),
    ).toBeVisible();
    await expect(
      phone.getByText(
        words(PRODUCTS.edit.done, { name: "Mtama mwekundu safi" }),
      ),
    ).toBeVisible();
    await expect(
      phone.getByRole("region", { name: PRODUCTS.page.details }),
    ).toContainText(PRODUCTS.page.yes);
  });

  await test.step("Acha kuuza asks why, and the page shows when and why, with Rudisha", async () => {
    await phone
      .getByRole("button", { name: PRODUCTS.stop.button, exact: true })
      .click();
    await sheet
      .getByLabel(PRODUCTS.statusReason, { exact: true })
      .fill("Msambazaji ameacha");
    await sheet
      .getByRole("button", { name: PRODUCTS.stop.button, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.stop.done, { name: "Mtama mwekundu safi" }),
      ),
    ).toBeVisible();
    const stopped = phone.getByRole("region", {
      name: PRODUCTS.stopped.title,
    });
    await expect(stopped).toContainText("Msambazaji ameacha");
    await expect(
      phone.getByRole("link", { name: PRODUCTS.change, exact: true }),
    ).toHaveCount(0);
  });

  await test.step("Bidhaa no longer lists it, and Zisizouzwa tena does", async () => {
    await phone.goto("/products/");
    await phone.getByRole("searchbox", { name: PRODUCTS.search }).fill("mtama");
    await expect(
      phone.getByText(words(PRODUCTS.none.found, { typed: "mtama" })),
    ).toBeVisible();
    await phone
      .getByRole("link", { name: /^Zisizouzwa tena \(\d+\)$/ })
      .click();
    await expect(
      phone.getByRole("heading", {
        name: PRODUCTS.stoppedList.title,
        level: 1,
      }),
    ).toBeVisible();
    await phone
      .getByRole("link", { name: "Mtama mwekundu safi", exact: true })
      .click();
  });

  await test.step("Rudisha asks why, and it is sold again, with Badilisha back", async () => {
    await phone
      .getByRole("button", { name: PRODUCTS.back.button, exact: true })
      .click();
    await sheet
      .getByLabel(PRODUCTS.statusReason, { exact: true })
      .fill("Imerudi sokoni");
    await sheet
      .getByRole("button", { name: PRODUCTS.back.button, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.back.done, { name: "Mtama mwekundu safi" }),
      ),
    ).toBeVisible();
    await expect(
      phone.getByRole("link", { name: PRODUCTS.change, exact: true }),
    ).toBeVisible();
  });

  await test.step("the seed's Pumba ya mahindi refuses Acha kuuza on the demo, and stays sold", async () => {
    await phone.goto("/products/");
    await phone
      .getByRole("searchbox", { name: PRODUCTS.search })
      .fill("pumba ya mahindi");
    await phone
      .getByRole("link", { name: "Pumba ya mahindi", exact: true })
      .click();
    await phone
      .getByRole("button", { name: PRODUCTS.stop.button, exact: true })
      .click();
    await sheet
      .getByLabel(PRODUCTS.statusReason, { exact: true })
      .fill("Najaribu");
    await sheet
      .getByRole("button", { name: PRODUCTS.stop.button, exact: true })
      .click();
    await expect(sheet.getByText(sw.errors.demo.products_fixed)).toBeVisible();
  });
});

// Needs Mtama mwekundu safi, which the two tests above make and rename: it runs after them, in this file's order
// (workers: 1, playwright.config.ts), as the one above runs after the add; alone, with --grep, it finds no Mtama.
test("Meneja adds Nusu kilo to Mtama, makes it first, and puts Mtama on Dawa; the seed's Pumba stays", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const sheet = phone.getByRole("dialog");
  const form = PRODUCTS.form;
  const units = phone
    .getByRole("region", { name: PRODUCTS.page.units })
    .getByRole("listitem");
  const sides = phone
    .getByRole("region", { name: PRODUCTS.sideSheet.title })
    .getByRole("listitem");

  await test.step("Meneja logs in on the phone and opens Mtama mwekundu safi from Bidhaa", async () => {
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
    await phone.getByRole("searchbox", { name: PRODUCTS.search }).fill("mtama");
    // Once the search has settled into the address, as a person taps once the list stops changing: the address's write
    // replaces the page's, and one that lands just after a tap takes the page back to Bidhaa (see the issue named in
    // CAT-8's Built).
    await expect(phone).toHaveURL(/\?q=mtama$/);
    await phone
      .getByRole("link", { name: "Mtama mwekundu safi", exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: "Mtama mwekundu safi", level: 1 }),
    ).toBeVisible();
  });

  await test.step("Ongeza kipimo adds Nusu kilo at 700 in one Hifadhi, and the page stays", async () => {
    await phone
      .getByRole("button", { name: PRODUCTS.unitSheet.add.button, exact: true })
      .click();
    await sheet.getByLabel(form.unit.name, { exact: true }).fill("Nusu kilo");
    await sheet
      .getByLabel(form.unit.wordOne, { exact: true })
      .fill("nusu kilo");
    await sheet
      .getByLabel(form.unit.wordMany, { exact: true })
      .fill("nusu kilo");
    await sheet
      .getByLabel(words(form.unit.factor, { unit: PRODUCTS.units.kg }), {
        exact: true,
      })
      .fill("0.5");
    await sheet.getByText(form.unit.weighed, { exact: true }).click();
    await sheet.getByLabel(form.unit.retail, { exact: true }).fill("700");
    await sheet
      .getByRole("button", { name: PRODUCTS.unitSheet.add.button, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.unitSheet.add.done, {
          unit: "Nusu kilo",
          name: "Mtama mwekundu safi",
        }),
      ),
    ).toBeVisible();
    await expect(units).toHaveCount(3);
    await expect(units.filter({ hasText: "Nusu kilo" })).toContainText(
      /TSh\s700/,
    );
  });

  await test.step("its Badilisha makes Nusu kilo the counter's first pick", async () => {
    await phone
      .getByRole("button", {
        name: words(PRODUCTS.unitSheet.change.buttonFor, { unit: "Nusu kilo" }),
      })
      .click();
    await sheet
      .getByRole("button", {
        name: PRODUCTS.unitSheet.change.firstButton,
        exact: true,
      })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.unitSheet.change.first, { unit: "Nusu kilo" }),
      ),
    ).toBeVisible();
    // The first pick leads the list, with its mark.
    await expect(units.nth(0)).toContainText("Nusu kilo");
    await expect(units.nth(0)).toContainText(PRODUCTS.unitSheet.firstMark);
  });

  await test.step("Weka upande puts it on Dawa, on Rafu 4, to buy more at 10 kg", async () => {
    await phone
      .getByRole("button", { name: PRODUCTS.sideSheet.put.button, exact: true })
      .click();
    // Dawa: the one side offered, picked already; tapped all the same, as a person would.
    await sheet
      .getByRole("radiogroup", { name: PRODUCTS.sideSheet.side })
      .getByText("Dawa", { exact: true })
      .click();
    await sheet
      .getByLabel(PRODUCTS.sideSheet.shelf, { exact: true })
      .fill("Rafu 4");
    await sheet
      .getByLabel(
        words(PRODUCTS.sideSheet.level, { unit: PRODUCTS.units.kg }),
        {
          exact: true,
        },
      )
      .fill("10");
    await sheet
      .getByRole("button", { name: PRODUCTS.sideSheet.put.button, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.sideSheet.put.done, {
          name: "Mtama mwekundu safi",
          side: "Dawa",
        }),
      ),
    ).toBeVisible();
    const dawa = sides.filter({ hasText: "Dawa" });
    await expect(dawa).toContainText("Rafu 4");
    await expect(dawa).toContainText(
      words(PRODUCTS.sideSheet.levelLine, {
        unit: PRODUCTS.units.kg,
        level: "10",
      }),
    );
    // On both sides now: nowhere left to put it.
    await expect(
      phone.getByRole("button", {
        name: PRODUCTS.sideSheet.put.button,
        exact: true,
      }),
    ).toHaveCount(0);
  });

  await test.step("the seed's Pumba ya mahindi refuses Weka upande on the demo", async () => {
    await phone.goto("/products/");
    await phone
      .getByRole("searchbox", { name: PRODUCTS.search })
      .fill("pumba ya mahindi");
    await phone
      .getByRole("link", { name: "Pumba ya mahindi", exact: true })
      .click();
    await phone
      .getByRole("button", { name: PRODUCTS.sideSheet.put.button, exact: true })
      .click();
    await sheet
      .getByRole("button", { name: PRODUCTS.sideSheet.put.button, exact: true })
      .click();
    await expect(sheet.getByText(sw.errors.demo.products_fixed)).toBeVisible();
  });
});

test("Meneja raises Pumba's bag from tomorrow, sets its buying price, and finds both on Historia ya bei", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const sheet = phone.getByRole("dialog");
  const bag = phone
    .getByRole("region", { name: PRODUCTS.page.units })
    .getByRole("listitem")
    .filter({ hasText: "Mfuko 50 kg" });
  const buying = phone.getByRole("region", { name: PRODUCTS.buying.title });
  // The shop's today, as the Sheet's date box starts at it; read from the page, so the test never asks the clock.
  let tomorrow = "";

  await test.step("Meneja logs in on the phone and opens the seed's Pumba ya mahindi from Bidhaa", async () => {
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
    await phone.getByRole("searchbox", { name: PRODUCTS.search }).fill("pumba");
    // Once the search has settled into the address, as in the vipimo's test above (#416).
    await expect(phone).toHaveURL(/\?q=pumba$/);
    await phone
      .getByRole("link", { name: "Pumba ya mahindi", exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: "Pumba ya mahindi", level: 1 }),
    ).toBeVisible();
    await expect(bag).toContainText(/TSh\s65,000/);
  });

  await test.step("Badilisha bei from today is refused beside Kuanzia lini on the demo", async () => {
    await phone
      .getByRole("button", { name: PRODUCTS.priceSheet.button, exact: true })
      .click();
    const day = sheet.getByLabel(PRODUCTS.priceSheet.day, { exact: true });
    const today = (await day.getAttribute("min")) ?? "";
    tomorrow = daysAfter(today, 1);
    await sheet
      .getByRole("group", { name: "Mfuko 50 kg" })
      .getByLabel(PRODUCTS.form.unit.retail, { exact: true })
      .fill("66000");
    await sheet
      .getByRole("button", { name: PRODUCTS.priceSheet.save, exact: true })
      .click();
    await expect(
      sheet.getByText(sw.errors.demo.prices_from_tomorrow),
    ).toBeVisible();
  });

  await test.step("from tomorrow it saves, and shows under the bag while today's stays", async () => {
    await sheet
      .getByLabel(PRODUCTS.priceSheet.day, { exact: true })
      .fill(tomorrow);
    await sheet
      .getByRole("button", { name: PRODUCTS.priceSheet.save, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.priceSheet.doneLater, {
          name: "Pumba ya mahindi",
          day: asShown(tomorrow),
        }),
      ),
    ).toBeVisible();
    await expect(bag).toContainText(/TSh\s65,000/);
    await expect(bag).toContainText(
      new RegExp(`${asShown(tomorrow)}: TSh\\s66,000`),
    );
  });

  await test.step("Bei ya kununua takes its first price from tomorrow", async () => {
    await expect(buying).toContainText(PRODUCTS.buying.none);
    await buying
      .getByRole("button", { name: PRODUCTS.change, exact: true })
      .click();
    await sheet.getByLabel(PRODUCTS.buying.day, { exact: true }).fill(tomorrow);
    await sheet
      .getByLabel(words(PRODUCTS.buying.cost, { unit: PRODUCTS.units.kg }), {
        exact: true,
      })
      .fill("1100");
    await sheet
      .getByRole("button", { name: PRODUCTS.buying.save, exact: true })
      .click();
    await expect(
      phone.getByText(
        words(PRODUCTS.buying.doneLater, {
          name: "Pumba ya mahindi",
          day: asShown(tomorrow),
        }),
      ),
    ).toBeVisible();
    await expect(buying).toContainText(
      new RegExp(`${asShown(tomorrow)}: TSh\\s1,100`),
    );
  });

  await test.step("Historia ya bei shows both, newest first, Meneja's beside the seed's Mfumo", async () => {
    await phone
      .getByRole("link", { name: PRODUCTS.history.title, exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: PRODUCTS.history.title, level: 1 }),
    ).toBeVisible();
    const prices = phone
      .getByRole("region", { name: PRODUCTS.history.prices })
      .getByRole("listitem");
    // Tomorrow's bag first; then the seed's bag and kilo from its first day.
    await expect(prices).toHaveCount(3);
    await expect(prices.first()).toContainText(
      `${asShown(tomorrow)} · Mfuko 50 kg`,
    );
    await expect(prices.first()).toContainText(/TSh\s66,000/);
    await expect(prices.first()).toContainText("Meneja");
    await expect(
      prices.filter({ hasText: PRODUCTS.history.system }),
    ).toHaveCount(2);
    const costs = phone
      .getByRole("region", { name: PRODUCTS.history.costs })
      .getByRole("listitem");
    await expect(costs).toHaveCount(1);
    await expect(costs.first()).toContainText(asShown(tomorrow));
    await expect(costs.first()).toContainText(/TSh\s1,100/);
    await expect(costs.first()).toContainText(PRODUCTS.history.came.manual);
    await expect(costs.first()).toContainText("Meneja");
  });
});

test("Meneja adds Nguruwe on Lebo za duka, fixes its words, and finds it on Bidhaa mpya; the seed's Kupe stays", async ({
  managersPhone,
}) => {
  const phone = await managersPhone.newPage();
  const sheet = phone.getByRole("dialog");
  const tagSheet = PRODUCTS.tagSheet;
  const mnyama = phone.getByRole("region", {
    name: PRODUCTS.tagGroups.animal,
  });

  await test.step("Meneja logs in on the phone and opens Lebo za duka from Bidhaa", async () => {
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
    await phone
      .getByRole("link", { name: PRODUCTS.tagsPage.link, exact: true })
      .click();
    await expect(
      phone.getByRole("heading", { name: PRODUCTS.tagsPage.title, level: 1 }),
    ).toBeVisible();
    // The seed's Kuku is in Mnyama already (backend/apps/demo/products.py).
    await expect(mnyama.getByText("Kuku", { exact: true })).toBeVisible();
  });

  await test.step("+ Ongeza lebo adds Nguruwe in Mnyama, and the page shows it", async () => {
    await phone
      .getByRole("button", { name: tagSheet.add.button, exact: true })
      .click();
    // The words of the row, not its box: the row is what a finger taps.
    await sheet.getByText(PRODUCTS.tagGroups.animal, { exact: true }).click();
    await sheet.getByLabel(tagSheet.name, { exact: true }).fill("Nguruwe");
    await sheet.getByLabel(tagSheet.synonyms, { exact: true }).fill("pig");
    await sheet.getByRole("button", { name: PRODUCTS.form.save }).click();
    await expect(
      phone.getByText(
        words(tagSheet.add.done, {
          name: "Nguruwe",
          group: PRODUCTS.tagGroups.animal,
        }),
      ),
    ).toBeVisible();
    await expect(sheet).toHaveCount(0);
    await expect(mnyama.getByText("Nguruwe", { exact: true })).toBeVisible();
    await expect(mnyama.getByText("pig", { exact: true })).toBeVisible();
  });

  await test.step("its Badilisha adds pigs to the words customers say", async () => {
    await phone
      .getByRole("button", {
        name: words(tagSheet.change.title, { name: "Nguruwe" }),
      })
      .click();
    await sheet
      .getByLabel(tagSheet.synonyms, { exact: true })
      .fill("pig, pigs");
    await sheet.getByRole("button", { name: PRODUCTS.form.save }).click();
    await expect(
      phone.getByText(words(tagSheet.change.done, { name: "Nguruwe" })),
    ).toBeVisible();
    await expect(mnyama.getByText("pig, pigs", { exact: true })).toBeVisible();
  });

  await test.step("the seed's Kupe refuses Badilisha on the demo", async () => {
    await phone
      .getByRole("button", {
        name: words(tagSheet.change.title, { name: "Kupe" }),
      })
      .click();
    await sheet.getByLabel(tagSheet.name, { exact: true }).fill("Kupee");
    await sheet.getByRole("button", { name: PRODUCTS.form.save }).click();
    await expect(sheet.getByText(sw.errors.demo.tags_fixed)).toBeVisible();
    await sheet.getByRole("button", { name: sw.sheet.cancel }).click();
  });

  await test.step("Bidhaa mpya's form offers Nguruwe under Mnyama", async () => {
    await phone.goto("/products/new/");
    await expect(
      phone
        .getByRole("group", { name: PRODUCTS.tagGroups.animal })
        .getByText("Nguruwe", { exact: true }),
    ).toBeVisible();
  });
});
