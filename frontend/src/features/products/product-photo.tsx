// product-photo.tsx — Picha, a product's photo at the top of its own page (CAT-8), as Jack chose it (17 Dec 2026): its
// own card, above Taarifa zake, as a worker's face tops their page. The card and its two sheets are the photos' own,
// shared with a worker's page (photo-card.tsx); what is a product's is here: its routes, its photo's smaller size, its
// address by the photo's id, its codes, and the page's one line.
//
// The photo shows to everyone who sees the product, as its box on Bidhaa does. Piga picha, Chagua picha and Ondoa picha
// show where Badilisha does: to whoever the server says may change it (`may_change`: product.manage on every side it
// is sold on, which the screen can't tell alone), and only while it is sold. The server asks who may all the same.
//
// Shrunk on the phone to 800 px and about 60 KB (PRODUCT_PHOTO), not a face's 1,600 px and 150 KB: the largest place it
// shows is this card, and Bidhaa loads 50 boxes at a time on a phone's bundle. Opened by its own id from the product's
// route (productPhotoAddress), which the browser may keep, as it is no person's data and its bytes never change.
//
// On the demo (Jack, CAT-8: A) a visitor's photo shows in the sheet and is kept nowhere: Hifadhi is off with
// demo.product_photos_fixed's sentence, as every visitor is Meneja and one kept would show to every visitor after. The
// seed's own photos still show. A product stopped meanwhile (product.archived) closes the sheet and says so, as a photo
// changed meanwhile does, and the page is read again, its buttons gone.
//
// Its news goes on the page's one line (news-line.tsx), with every other Sheet's on the page: only the last thing done
// stands.
//
// "use client": it asks the store, and hands the card a product's own calls.
"use client";

import {
  type QueryClient,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { api } from "@/api/client";
import { answerOf } from "@/api/refusal";
import { askDemoOpen, DEMO_OPEN } from "@/features/devices/demo";
import { PhotoCard } from "@/features/photos/photo-card";
import type { PhotoOf } from "@/features/photos/photo-of";
import { PRODUCT_PHOTO } from "@/lib/shrink-photo";

import type { NewsLine } from "./news-line";
import {
  keepProduct,
  type Product,
  productPhotoAddress,
  PRODUCTS,
} from "./products";

/** A product stopped meanwhile closes the sheet, beside a photo changed meanwhile. */
const CHANGED_MEANWHILE: ReadonlySet<string> = new Set(["product.archived"]);

/** A product's photo, as the shared card and its sheets need it (photo-of.ts). */
function photoOf(product: Product, store: QueryClient): PhotoOf<Product> {
  return {
    name: product.name,
    photo: product.photo,
    address: (photo) => productPhotoAddress(product.id, photo),
    save: async (photo, id, insteadOf) =>
      answerOf(
        api.PUT("/api/v1/catalog/products/{id}/photo/", {
          params: {
            path: { id: product.id },
            // None is said by leaving it out.
            query: { photo: id, instead_of: insteadOf ?? undefined },
          },
          // The photo's bytes alone, past the client's JSON, as a worker's go (worker-photo.tsx): fetch gives an
          // ArrayBuffer its length, so the route never has to answer 411 for want of one.
          body: (await photo.arrayBuffer()) as unknown as string,
          bodySerializer: (body) => body,
          headers: { "Content-Type": photo.type },
        }),
      ),
    remove: (photo, reason) =>
      answerOf(
        api.POST("/api/v1/catalog/products/{id}/remove-photo/", {
          params: { path: { id: product.id } },
          body: { photo, reason },
        }),
      ),
    photoOf: (changed) => changed.photo,
    nameOf: (changed) => changed.name,
    // The page as the server answered, in place of its own read, and Bidhaa's list asked again, so its box shows the
    // new photo too (keepProduct).
    keep: (changed) => keepProduct(store, changed),
    refresh: () => void store.invalidateQueries({ queryKey: PRODUCTS }),
    changedMeanwhile: CHANGED_MEANWHILE,
    reasonRequired: "product.reason_required",
    demoCode: "demo.product_photos_fixed",
    shrink: PRODUCT_PHOTO,
  };
}

export function ProductPhoto({
  product,
  line,
}: {
  product: Product;
  /** The page's one line, for every Sheet on it (news-line.tsx). */
  line: NewsLine;
}) {
  const store = useQueryClient();
  // Where Badilisha shows (see the top).
  const showButtons = product.may_change && product.status === "active";
  // Whether this is the demo, asked only once the buttons show, and once a visit: it changes only on a deploy, as on a
  // worker's page (worker-page.tsx). Unknown, or not answered, Hifadhi is on: the server refuses on the demo all the
  // same (demo.product_photos_fixed). Asked here, a part always on the page while the product is.
  const demo = useQuery({
    queryKey: DEMO_OPEN,
    queryFn: askDemoOpen,
    staleTime: Infinity,
    enabled: showButtons,
  });
  return (
    <PhotoCard
      of={photoOf(product, store)}
      showButtons={showButtons}
      demo={demo.data === true}
      line={line}
    />
  );
}
