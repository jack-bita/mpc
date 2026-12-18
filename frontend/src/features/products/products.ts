// products.ts — the shop's products as the office reads them (CAT-3, 03 §5.10): who may open Bidhaa, the list's place
// in the store of server answers, the list read a page at a time, with the server's search, and one product's own
// page (CAT-4).
//
// GET /api/v1/catalog/products/?q=… answers the active products the person sees, A to Z, 50 at a time: those sold on a
// side they work on, each with its sides, its default unit and today's price; and whether the search only came close
// (`close`). The server searches: a product's name, other names and tags, case and accents ignored (03 §5.14).
//
// GET /api/v1/catalog/products/{id}/ answers one of them in full: its details, the sides it is sold on that the person
// sees, its tags, and each active selling unit with today's prices; "not found" for one sold on no side they see.
//
// Bidhaa mpya (CAT-4): who may open it, the shop's tags it offers (GET /api/v1/catalog/tags/), and the new product
// put in the store as POST /api/v1/catalog/products/ answers it.
//
// Badilisha (CAT-9): its page's address, and the way back from it to the product's page (backToProduct); the product
// as PATCH /api/v1/catalog/products/{id}/ answers it goes in the store as an add's does (keepProduct). Zisizouzwa
// tena: GET /api/v1/catalog/products/stopped/ answers the stopped products the person sees, newest stop first, 50 at
// a time, each with since when and why; Bidhaa's list answer counts them (`stopped`) for its link.
//
// Picha (CAT-8): where a product's photo opens, its box's and its page's (productPhotoAddress).
//
// Historia ya bei (CAT-5): its page's address, and its two lists' place in the store, asked again with every change of
// the product (keepProduct); the lists themselves are read by its page (price-history.tsx).
"use client";

import {
  keepPreviousData,
  type QueryClient,
  useInfiniteQuery,
  useQuery,
} from "@tanstack/react-query";

import type { useRouter } from "next/navigation";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import type { components } from "@/api/schema";
import { mayGoBack } from "@/components/in-app-moves";
import {
  type SideKeys,
  sidesWhere,
  type WhoIsHere,
} from "@/features/people/who-is-here";

export type ProductLine = components["schemas"]["ProductLine"];
/** One product in full, as its own page shows it, and as Bidhaa mpya's Hifadhi answers (CAT-4). */
export type Product = components["schemas"]["Product"];
/** One of the shop's tags, as Bidhaa mpya offers it: its group (animal, use, brand, type) and its name. */
export type Tag = components["schemas"]["Tag"];
/** One of the shop's tags as Lebo za duka shows it: with its synonyms and the version its Badilisha sends (CAT-10). */
export type ShopTag = components["schemas"]["ShopTag"];

/** A tag's group, as the server names it, in the books' order, the one every screen shows them in: Mnyama, Matumizi,
 * Chapa, Aina. Their words come from the books, by code (ADR-0040). Bidhaa mpya's form and Lebo za duka (CAT-10). */
export const TAG_GROUPS = ["animal", "use", "brand", "type"] as const;
export type TagGroup = (typeof TAG_GROUPS)[number];
/** A page of the server's answer, and the search it answers. */
type ProductsPage = components["schemas"]["PaginatedProductLineList"] & {
  asked: string;
};

/** The four units a product is counted in (02 §6), by their codes: their words come from the books (ADR-0040). Shared by
 * the product's page and Bidhaa mpya, and by CAT-9's change of a product. */
export const UNIT_CODES = ["kg", "L", "pcs", "m"] as const;
export type UnitCode = (typeof UNIT_CODES)[number];

/** Bidhaa, the list. */
export const PRODUCTS_PAGE = "/products/";

/** The products' place in the store of server answers. */
export const PRODUCTS = ["catalog", "products"] as const;

/** Zisizouzwa tena's place in the store of server answers (CAT-9). */
export const STOPPED_PRODUCTS = [...PRODUCTS, "stopped"] as const;

/** Bidhaa mpya, the form, opened from Ongeza on Bidhaa (CAT-4). */
export const NEW_PRODUCT_PAGE = "/products/new/";

/** The address's name for the product a page shows: /products/view/?id=…. */
export const PRODUCT_PARAM = "id";

/** One product's own page. A query string, not a [id] page: the app is plain files built ahead of time (ADR-0016). */
export function productPage(id: string): string {
  return `${PRODUCTS_PAGE}view/?${new URLSearchParams({ [PRODUCT_PARAM]: id }).toString()}`;
}

/** Where an <img> opens a product's photo (CAT-8): GET /api/v1/catalog/products/{id}/photo/, which hands it to whoever
 * sees the product, never through the photos' general route, which refuses it. By the photo's own id, as the page and
 * the box name it: the server answers it only while the product still shows that photo, so the browser may keep it (a
 * year, `private`), and a new photo is a new address. An address for an <img>, not a call of the typed client: the
 * browser asks for it itself, and sends the office's login with it (photo-address.ts). */
export function productPhotoAddress(product: string, photo: string): string {
  return `/api/v1/catalog/products/${product}/photo/?${new URLSearchParams({ photo }).toString()}`;
}

/** Historia ya bei, every price of a product, opened from the link at the foot of its page's Vipimo (CAT-5). */
export function priceHistoryPage(id: string): string {
  return `${PRODUCTS_PAGE}history/?${new URLSearchParams({ [PRODUCT_PARAM]: id }).toString()}`;
}

/** A product's two histories' place in the store of server answers (CAT-5): asked again with every change of the
 * product (keepProduct), as a new price or buying price is one more row there. */
export function historyOf(id: string) {
  return [...PRODUCTS, "history", id] as const;
}

/** Zisizouzwa tena, the stopped products, opened from the link at Bidhaa's foot (CAT-9). */
export const STOPPED_PAGE = "/products/stopped/";

/** Lebo za duka, the shop's Lebo, opened from Bidhaa, under its search box, and from Bidhaa mpya's form while the shop
 * has none (CAT-10). */
export const TAGS_PAGE = "/products/tags/";

/** Badilisha, a product's fields and Lebo on a page of its own, opened from its page (CAT-9). */
export function editProductPage(id: string): string {
  return `${PRODUCTS_PAGE}edit/?${new URLSearchParams({ [PRODUCT_PARAM]: id }).toString()}`;
}

/** Back to a product's page from Badilisha, done: where the page's arrow goes, so the form never stays in the tab's
 * history (UI-11's review); its page in this one's place when the tab came here from outside the app. */
export function backToProduct(
  router: ReturnType<typeof useRouter>,
  id: string,
): void {
  if (mayGoBack()) router.back();
  else router.replace(productPage(id));
}

/** The address's name for what was typed in the search box: /products/?q=kupe. */
export const SEARCH_PARAM = "q";

/** The longest search the server takes, as long as a product's name (ProductsQuery, 400 max_length past it). */
export const SEARCH_MOST = 100;

/** Whether the person may open Bidhaa: they work on a side. Seeing the products asks no key of its own: whoever works
 * on a side sees what is sold there, as the counter shows every seller the same names and prices (CAT-3). */
export function mayOpenProducts(me: WhoIsHere): boolean {
  return me.permissions.sides.length > 0;
}

/** The sides a person may start a new product on: those where they hold both product.manage and price.change, in the
 * server's order. The form types each kipimo's price, so a side where they may add a product but not price it is not
 * offered, and nothing is refused at the end (CAT-4's default; every role with the first holds the second today). A key
 * on the whole shop is counted on every side already (sidesWhere). */
export function sidesToAddOn(me: WhoIsHere): SideKeys[] {
  const pricing = new Set(
    sidesWhere(me, "price.change").map((side) => side.id),
  );
  return sidesWhere(me, "product.manage").filter((side) =>
    pricing.has(side.id),
  );
}

/** Whether Ongeza shows on Bidhaa, and Bidhaa mpya has a form: a side at least to add a product on. */
export function mayAddProducts(me: WhoIsHere): boolean {
  return sidesToAddOn(me).length > 0;
}

/** The products a search finds, a page at a time; every product the person sees for an empty one. Asked once the page
 * knows who is here (`on`). While a new search goes, the last answer stays on the screen (keepPreviousData), so the
 * boxes don't vanish and come back at each pause in the typing; each page keeps the search it answers (`asked`), so
 * what the page says about the boxes on show names their search, not the one on its way (CAT-3's review). */
export function useProducts(asked: string, on: boolean) {
  return useInfiniteQuery({
    queryKey: [...PRODUCTS, "list", asked],
    queryFn: async ({ pageParam }): Promise<ProductsPage> => ({
      ...(await answerOf(
        api.GET("/api/v1/catalog/products/", {
          params: {
            query: {
              ...(asked === "" ? {} : { q: asked }),
              ...(pageParam === null ? {} : { cursor: pageParam }),
            },
          },
        }),
      )),
      asked,
    }),
    initialPageParam: null as string | null,
    // The next page's address, in full; only its cursor is ours to send back.
    getNextPageParam: (last) =>
      last.next ? new URL(last.next).searchParams.get("cursor") : null,
    placeholderData: keepPreviousData,
    enabled: on,
  });
}

/** One product in full, from the store of server answers; nothing is asked while the address names none (`null`). */
export function useProduct(id: string | null) {
  return useQuery({
    queryKey: [...PRODUCTS, "one", id],
    queryFn: () =>
      answerOf(
        api.GET("/api/v1/catalog/products/{id}/", {
          // Never null here: the query runs only once `enabled`.
          params: { path: { id: id ?? "" } },
        }),
      ),
    enabled: id !== null,
  });
}

/** The stopped products, newest stop first, a page at a time (CAT-9). Asked once the page knows who is here (`on`). */
export function useStoppedProducts(on: boolean) {
  return useInfiniteQuery({
    queryKey: STOPPED_PRODUCTS,
    queryFn: ({ pageParam }) =>
      answerOf(
        api.GET("/api/v1/catalog/products/stopped/", {
          params: {
            query: pageParam === null ? {} : { cursor: pageParam },
          },
        }),
      ),
    initialPageParam: null as string | null,
    // The next page's address, in full; only its cursor is ours to send back.
    getNextPageParam: (last) =>
      last.next ? new URL(last.next).searchParams.get("cursor") : null,
    enabled: on,
  });
}

/** The shop's tags, by group, then A to Z, in one answer (CAT-4): a shop holds dozens, never thousands; each with its
 * synonyms and version, and whether the person may add one and change one, for Lebo za duka (CAT-10). Asked once the
 * screen knows who is here (`on`). One read for both screens, so a lebo added on Lebo za duka is on Bidhaa mpya's form. */
export function useTags(on: boolean) {
  return useQuery({
    queryKey: ["catalog", "tags"],
    queryFn: () => answerOf(api.GET("/api/v1/catalog/tags/")),
    enabled: on,
  });
}

/** A product just added, changed, stopped or brought back (CAT-9): its own page shows it at once from the answer, with
 * no wait; Bidhaa's list and Zisizouzwa tena ask again, as a new name may fall on any of their pages, and Bidhaa counts
 * the stopped ones. Never its own read, which a slower answer of the same product could overwrite with an older one;
 * and a read of it already on its way, as one started when the tab came back into view, is cancelled first, or it
 * would land after this answer with the product as it was (CAT-9's review). Its Historia ya bei asks again too, as a
 * new price is one more row there (CAT-5). */
export function keepProduct(store: QueryClient, product: Product): void {
  const one = [...PRODUCTS, "one", product.id];
  void store.cancelQueries({ queryKey: one });
  store.setQueryData(one, product);
  void store.invalidateQueries({ queryKey: [...PRODUCTS, "list"] });
  void store.invalidateQueries({ queryKey: STOPPED_PRODUCTS });
  void store.invalidateQueries({ queryKey: historyOf(product.id) });
}
