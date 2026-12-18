// products.test.ts — keepProduct (CAT-9's review): the product an answer brings is the one its page shows, even when a
// read of the same product was already on its way, as one started when the tab came back into view. That slower read
// holds the product as it was before the change, and landing after it would show Pumba sold again, with an old version
// whose next tap is refused (409). And Historia ya bei is asked again with every change, as a new price is one more row
// there (CAT-5).
import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import { product } from "@/test/products";

import { historyOf, keepProduct, type Product, PRODUCTS } from "./products";

describe("keepProduct", () => {
  it("is never overwritten by a read of the same product that was already on its way", async () => {
    const store = new QueryClient();
    const key = [...PRODUCTS, "one", product().id];
    const before = product({ version: 2 });
    const stopped = product({ version: 3, status: "archived" });
    // A read started before the change, whose answer comes after it: the product as it was.
    let land: (value: Product) => void = () => undefined;
    const slow = store.fetchQuery({
      queryKey: key,
      queryFn: () => new Promise<Product>((resolve) => (land = resolve)),
    });

    keepProduct(store, stopped);
    land(before);
    await slow.catch(() => undefined);

    expect(store.getQueryData<Product>(key)).toEqual(stopped);
  });

  it("asks the product's Historia ya bei again", () => {
    const store = new QueryClient();
    const prices = [...historyOf(product().id), "prices"];
    store.setQueryData(prices, { pages: [], pageParams: [] });

    keepProduct(store, product());

    expect(store.getQueryState(prices)?.isInvalidated).toBe(true);
  });
});
