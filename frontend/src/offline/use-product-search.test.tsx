// use-product-search.test.tsx — the counter's search follows the laptop's product list (CAT-7): built
// from the drawers when a screen opens, and built again when a pull changes them, with no reload, so
// Meneja's new product is found at the counter after the laptop's next sync.
// Fake data: the made-up shop of src/test/catalog.ts.
import { act, renderHook, waitFor } from "@testing-library/react";
import Dexie from "dexie";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { saveDevice, useThisDevice } from "@/features/devices/this-device";
import {
  KUPE,
  product,
  tagged,
  theLaptopSells,
  TIKIMALIZA,
} from "@/test/catalog";
import { DAWA_LAPTOP, VYAKULA } from "@/test/devices";
import { PUMBA } from "@/test/shop-lists";

import { databaseName } from "./db";
import { findProducts, type ProductSearch } from "./search";
import { closeShopDatabases, shopDatabase } from "./this-shop";
import { useProductSearch } from "./use-product-search";

const db = () => shopDatabase(DAWA_LAPTOP.shop.id);

/** The names a search finds, sorted: the order is search.rank.test.ts's. */
function namesFor(search: ProductSearch | undefined, typed: string): string[] {
  if (search === undefined) return [];
  return findProducts(search, typed)
    .products.map((item) => item.name)
    .sort();
}

afterEach(async () => {
  closeShopDatabases();
  await Dexie.delete(databaseName(DAWA_LAPTOP.shop.id));
  localStorage.clear();
});

describe("the counter's search on a laptop not registered", () => {
  it("is not there: no shop, so no product list", () => {
    const { result } = renderHook(() => useProductSearch());
    expect(result.current).toBeUndefined();
  });
});

describe("the counter's search on a laptop moved to another shop", () => {
  const OTHER_SHOP = "019a5e00-0000-7000-8000-0000000000a2";

  afterEach(async () => {
    closeShopDatabases();
    await Dexie.delete(databaseName(OTHER_SHOP));
  });

  it("never shows the old shop's products, not even for one draw", async () => {
    // The Dawa laptop sells Tikimaliza; another tab then registers it to another shop, whose list is
    // empty. Every draw is kept, with the shop the device named at that draw.
    saveDevice(DAWA_LAPTOP);
    await theLaptopSells(db());
    const draws: { shop: string | undefined; found: string[] }[] = [];
    const { result } = renderHook(() => {
      const shop = useThisDevice()?.shop.id;
      const search = useProductSearch();
      draws.push({ shop, found: namesFor(search, "tikimaliza") });
      return search;
    });
    await waitFor(() =>
      expect(namesFor(result.current, "tikimaliza")).toEqual([TIKIMALIZA.name]),
    );

    act(() => {
      saveDevice({
        ...DAWA_LAPTOP,
        shop: { ...DAWA_LAPTOP.shop, id: OTHER_SHOP },
      });
    });
    await waitFor(() => expect(result.current).toBeDefined());

    // No draw for the other shop holds Tikimaliza.
    const leaked = draws.filter(
      (draw) => draw.shop === OTHER_SHOP && draw.found.length > 0,
    );
    expect(leaked).toEqual([]);
    expect(draws.some((draw) => draw.shop === OTHER_SHOP)).toBe(true);
  });
});

describe("the counter's search", () => {
  beforeEach(async () => {
    saveDevice(DAWA_LAPTOP);
    await theLaptopSells(db());
  });

  it("is built from the laptop's drawers", async () => {
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() =>
      expect(namesFor(result.current, "tikimaliza")).toEqual([TIKIMALIZA.name]),
    );
  });

  it("reads this laptop's own side: its shelves, never another side's", async () => {
    // On the Dawa laptop, B7 is Tikimaliza's Dawa shelf; F9 is Pumba's shelf on Vyakula, which means
    // nothing here. A hook that built the index for no side, or the wrong one, would miss both.
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() =>
      expect(namesFor(result.current, "b7")).toEqual([TIKIMALIZA.name]),
    );
    expect(namesFor(result.current, "f9")).toEqual([]);
  });

  it("follows the device to its side: on Vyakula's laptop, Vyakula's shelves", async () => {
    saveDevice({ ...DAWA_LAPTOP, homeSide: VYAKULA });
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() =>
      expect(namesFor(result.current, "f9")).toEqual([PUMBA.name]),
    );
    expect(namesFor(result.current, "b7")).toEqual([]);
  });

  it("finds a product a pull adds, with no reload", async () => {
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() => expect(result.current).toBeDefined());
    expect(namesFor(result.current, "kupeshamba")).toEqual([]);

    // What a pull writes when Meneja adds a product with the lebo Kupe.
    const added = product(395, "Kupeshamba 250 ml");
    await act(async () => {
      await db().product.put(added);
      await db().product_tag.put(tagged(396, added, KUPE));
    });

    await waitFor(() =>
      expect(namesFor(result.current, "kupeshamba")).toEqual([added.name]),
    );
    expect(namesFor(result.current, "kupe")).toContain(added.name);
  });

  it("finds a renamed product by its new name, and no longer by its old one", async () => {
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() =>
      expect(namesFor(result.current, "tikimaliza")).toEqual([TIKIMALIZA.name]),
    );

    await act(async () => {
      await db().product.put({ ...TIKIMALIZA, name: "Tikimbali 100 ml" });
    });

    await waitFor(() =>
      expect(namesFor(result.current, "tikimbali")).toEqual([
        "Tikimbali 100 ml",
      ]),
    );
    expect(namesFor(result.current, "tikimaliza")).toEqual([]);
  });

  it("no longer finds a product a pull archives", async () => {
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() =>
      expect(namesFor(result.current, "tikimaliza")).toEqual([TIKIMALIZA.name]),
    );

    // An archive takes the product's row off the laptop; its lebo links and sides stay (CAT-6).
    await act(async () => {
      await db().product.delete(TIKIMALIZA.id);
    });

    await waitFor(() =>
      expect(namesFor(result.current, "tikimaliza")).toEqual([]),
    );
  });

  it("finds by a lebo's new other word, once a pull brings it", async () => {
    const { result } = renderHook(() => useProductSearch());
    await waitFor(() => expect(result.current).toBeDefined());
    expect(namesFor(result.current, "papasi")).toEqual([]);

    // Meneja adds "papasi" (another word for ticks) to the lebo Kupe (CAT-10).
    await act(async () => {
      await db().tag.put({ ...KUPE, synonyms: [...KUPE.synonyms, "papasi"] });
    });

    await waitFor(() =>
      expect(namesFor(result.current, "papasi")).toHaveLength(2),
    );
  });
});
