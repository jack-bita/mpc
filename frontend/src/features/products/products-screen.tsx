// products-screen.tsx — Bidhaa, the shop's products, as Jack pictured it (CAT-3, 5 Dec 2026): a search box at the top,
// then a box per product, laid out by the screen's width, one under the other on a phone, two side by side on a tablet,
// three on a laptop. Each box: its photo, small, left of the name, if it has one (CAT-8; Jack: A); the name; the other
// names customers say, in grey; the sides it is sold on; its default selling unit and today's price, or "Bado haina
// bei". A to Z, 50 at a time, with Onyesha zaidi.
//
// The search asks the server (03 §5.14), once the typing pauses (use-settled.ts), never at every key; it is kept in
// the address (?q=kupe), so coming back finds it; `/` reaches it on a laptop (search-key.ts). When nothing holds what
// was typed, the server sends what comes close, and the page says so above it, so "pmba" bringing Pumba is never taken
// for an exact match.
//
// A box's name opens the product's own page (product-page.tsx, CAT-4). Ongeza, at the title row's far end, opens Bidhaa
// mpya (new-product-screen.tsx, CAT-4), for someone who may add a product on a side (mayAddProducts). At its foot,
// once the shop has stopped selling one, "Zisizouzwa tena (2)" opens those (stopped-screen.tsx, CAT-9), each with
// Rudisha on its page. Under the search box, "Lebo za duka" opens the shop's Lebo (tags-screen.tsx, CAT-10). The photo
// is set on the product's own page (product-photo.tsx, CAT-8). Arrived from a product's page whose side's Ondoa took
// the product off every side the person sees, it shows that Sheet's line at its top (page-news.ts, CAT-11's review).
//
// An office screen: it asks the server through the store of server answers (rule 5), and needs the internet, which the
// office area says while it is gone. The server keeps the products to the sides the person works on.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import { Button, ButtonLink } from "@/components/design/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/design/card";
import { Input } from "@/components/design/input";
import { PageHeader } from "@/components/design/page-header";
import { TextLink } from "@/components/design/text-link";
import { useSlashToSearch } from "@/components/search-key";
import { useWordInAddress } from "@/components/tab-in-address";
import { useSettled } from "@/components/use-settled";
import { useWhoIsHere } from "@/features/people/who-is-here";
import { Decimal } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";

import { Arrived } from "./news-line";
import { forgetNews, peekNews } from "./page-news";
import {
  mayAddProducts,
  NEW_PRODUCT_PAGE,
  type ProductLine,
  productPage,
  productPhotoAddress,
  SEARCH_MOST,
  SEARCH_PARAM,
  STOPPED_PAGE,
  TAGS_PAGE,
  useProducts,
} from "./products";

export function ProductsScreen() {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // The line a side's Ondoa left for Bidhaa (page-news.ts), read once as the page first draws, then spent, so it never
  // shows twice; a note left for a product's page isn't this page's.
  const [arrived] = useState(() => {
    const note = peekNews();
    return note?.product === null ? note.sentence : null;
  });
  useEffect(() => forgetNews(), []);
  // What was typed, and what is asked: the typed text once it has stayed for a moment, trimmed, so the server is asked
  // once a pause. The address keeps what is asked, written only then: a word per key would be a hundred address
  // changes a minute, which Safari refuses past about a hundred.
  const [inAddress, keepInAddress] = useWordInAddress(SEARCH_PARAM);
  const [typed, setTyped] = useState(inAddress ?? "");
  const asked = useSettled(typed.trim());
  useEffect(() => {
    if (asked !== (inAddress ?? "")) keepInAddress(asked === "" ? null : asked);
  }, [asked, inAddress, keepInAddress]);
  const box = useRef<HTMLInputElement>(null);
  useSlashToSearch(box);
  // Asked here, in the part always on the page, and handed down as values: never by the part that shows them, which
  // would ask again at each mount on a failed read (frontend rules). Asked once the page knows who is here.
  const here = who.data !== undefined;
  const list = useProducts(asked, here);
  // Until the first answer: "Subiri kidogo…", never a title with nothing under it. The line is on the page from the
  // start and only its words change, as one that comes with its words in it often goes unsaid (offline-banner.tsx).
  const isWaiting = who.isPending || (here && list.isPending);
  // A new search on its way, the last answer's boxes still showing (keepPreviousData): said, or a slow answer, as on a
  // demo waking up, looks like no answer, and a screen reader hears nothing change.
  const searching = list.isPlaceholderData && list.isFetching;

  return (
    // Wide enough for three boxes side by side on a laptop.
    <div className="grid max-w-6xl gap-6">
      <PageHeader
        title={t("title")}
        intro={t("intro")}
        // The page's one main button, as Wafanyakazi's Ongeza (UI-11): a link, to a page of its own.
        action={
          who.data && mayAddProducts(who.data) ? (
            <ButtonLink href={NEW_PRODUCT_PAGE} size="normal">
              {t("add")}
            </ButtonLink>
          ) : null
        }
      />
      <p role="status" className={isWaiting ? "text-lg" : "sr-only"}>
        {isWaiting ? loginWords("waiting") : null}
      </p>
      {arrived ? <Arrived sentence={arrived} /> : null}
      {/* Not logged in ("Ingia kwanza"), no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      {/* Drawn once the server has said who is here: the box reads the address, which the page built ahead of time
          has none of (tab-in-address.ts), so drawn sooner, the built page and the browser's first draw would
          differ. */}
      {here ? (
        <>
          <div role="search" className="grid max-w-md gap-2">
            <Input
              ref={box}
              type="search"
              aria-label={t("search")}
              placeholder={t("search")}
              maxLength={SEARCH_MOST}
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
            />
            {/* On the page from the start, only its words change, as "Subiri kidogo…" above. */}
            <p
              role="status"
              className={searching ? "text-muted-foreground" : "sr-only"}
            >
              {searching ? t("searching") : null}
            </p>
          </div>
          {/* The shop's Lebo, which the search finds products by (CAT-10): for anyone who sees a side, as the form
              shows them too; the page holds its buttons for whoever may. */}
          <p>
            <TextLink href={TAGS_PAGE}>{t("tagsPage.link")}</TextLink>
          </p>
          <ProductList
            products={list.data?.pages.flatMap((page) => page.results)}
            // The search the boxes on show answer: while a new one goes, the last answer stays (keepPreviousData), and
            // "Zinazokaribia" above Pumba must name "pmba", which it came close to, never the "pumba" on its way.
            asked={list.data?.pages[0]?.asked ?? asked}
            close={list.data?.pages[0]?.close ?? false}
            error={list.isFetchNextPageError ? null : list.error}
            moreError={list.isFetchNextPageError ? list.error : null}
            hasMore={list.hasNextPage}
            loadingMore={list.isFetchingNextPage}
            showMore={() => void list.fetchNextPage()}
          />
          {/* The stopped products the person sees, counted by the list's answer: a link only once there is one. */}
          {(list.data?.pages[0]?.stopped ?? 0) > 0 ? (
            <p>
              <TextLink href={STOPPED_PAGE}>
                {t("stoppedList.link", {
                  count: list.data?.pages[0]?.stopped ?? 0,
                })}
              </TextLink>
            </p>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

/** The boxes, and Onyesha zaidi while there are more. */
function ProductList({
  products,
  asked,
  close,
  error,
  moreError,
  hasMore,
  loadingMore,
  showMore,
}: {
  products: ProductLine[] | undefined;
  /** The search these products answer, "" for none: what an empty list, or a close one, says it was. Theirs, not the
   * search on its way. */
  asked: string;
  /** Nothing held the search, and these only come close. */
  close: boolean;
  error: Error | null;
  /** Why Onyesha zaidi brought nothing: said beside the button, where the person is, not above fifty boxes. */
  moreError: Error | null;
  hasMore: boolean;
  loadingMore: boolean;
  showMore: () => void;
}) {
  const t = useTranslations("products");
  const list = useRef<HTMLUListElement>(null);
  // The box to move to once more come: the first new one, its title. The button that asked may be gone by then, with
  // the keyboard's place, and a screen reader would be left at the top of the page.
  const firstNew = useRef<number | null>(null);
  const shown = products?.length ?? 0;
  useEffect(() => {
    if (firstNew.current === null) return;
    if (shown > firstNew.current) {
      list.current
        ?.querySelectorAll<HTMLElement>("h2")
        [firstNew.current]?.focus();
      firstNew.current = null;
    } else if (moreError !== null) {
      // Refused: no box of that press will come. Kept, the keyboard would jump to a box the next time the list grew by
      // itself, wherever the person had gone by then (as on Tofauti).
      firstNew.current = null;
    }
  }, [shown, moreError]);

  return (
    <div className="grid gap-4">
      {/* A failed read shows its reason above the boxes. The same search asked again (the tab back in view) that fails
          keeps the boxes it read before, under the reason. A new search that fails shows the reason alone: the last
          search's boxes under it would read as its answer (TanStack keeps a placeholder only while a read waits). */}
      <ApiErrorAlert error={error} />
      {products === undefined ? null : products.length === 0 ? (
        <p>
          {asked === "" ? t("none.all") : t("none.found", { typed: asked })}
        </p>
      ) : (
        <>
          {close ? <p>{t("close", { typed: asked })}</p> : null}
          {/* A list, so a screen reader says how many there are. role="list" written out: Safari with VoiceOver stops
              calling a <ul> a list once its bullets are styled away, as Tailwind does. The columns by the screen's
              width (Jack): one, then two from a tablet's 640 px (sm), three from a laptop's 1024 px (lg). */}
          <ul
            ref={list}
            role="list"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
          >
            {products.map((product) => (
              <li key={product.id}>
                <ProductBox product={product} />
              </li>
            ))}
          </ul>
        </>
      )}
      {hasMore ? (
        <div>
          <Button
            kind="second"
            size="normal"
            disabled={loadingMore}
            onClick={() => {
              firstNew.current = shown;
              showMore();
            }}
          >
            {t("more")}
          </Button>
        </div>
      ) : null}
      <ApiErrorAlert error={moreError} />
    </div>
  );
}

/** [photo] "Pumba ya mahindi" / "pumba, bran" / "Vyakula" / "Mfuko 50 kg" / "TSh 65,000". */
function ProductBox({ product }: { product: ProductLine }) {
  const t = useTranslations("products");
  // The photo the browser failed to open, by its id: taken away, never a broken picture, and a newer one still shows.
  const [failed, setFailed] = useState<string | null>(null);
  const photo =
    product.photo !== null && product.photo !== failed ? product.photo : null;
  return (
    // h-full: the boxes of one row as tall as the tallest, as Jack's picture lines them up.
    <Card className="h-full">
      <CardHeader className="flex items-start gap-3">
        {/* The product's photo, small, left of its name (CAT-8; Jack: A); none when it has none (Jack, CAT-3: A). From
            the product's own route, by the photo's id, which the browser may keep (productPhotoAddress); asked for only
            as the box comes into view, as Bidhaa shows 50 at a time on a phone's bundle. alt="": the name stands
            beside it, so a screen reader says it once. Not shrunk by Next.js, which a static app can't: the phone
            shrank it already (photo-sheet.tsx). */}
        {photo === null ? null : (
          <Image
            key={photo}
            unoptimized
            src={productPhotoAddress(product.id, photo)}
            alt=""
            width={56}
            height={56}
            loading="lazy"
            className="size-14 shrink-0 rounded-lg object-cover"
            onError={() => setFailed(photo)}
          />
        )}
        <div className="grid min-w-0 gap-1.5">
          <CardTitle>
            {/* A heading, so a screen reader can go box by box; reached from code only (tabIndex -1), as Onyesha zaidi
              moves the keyboard to the first new one. */}
            <h2 tabIndex={-1} className="outline-none">
              {/* The name opens its own page (CAT-4): a link, as a worker's name on Wafanyakazi is, so the move stays
                in the app and the page's arrow comes back here, to the same search. */}
              <TextLink href={productPage(product.id)}>{product.name}</TextLink>
            </h2>
          </CardTitle>
          {/* The words customers say, in the pale grey. A comma between, as the shop types them and Jack's picture shows,
            the same in both languages: Swahili's list joins the last two with "na", and "pumba na bran" reads as two
            things, not two names for one. */}
          {product.other_names.length > 0 ? (
            <CardDescription>{product.other_names.join(", ")}</CardDescription>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="grid gap-1">
        {/* The sides it is sold on that the person sees, as the shop names them. */}
        <p>{product.sides.join(", ")}</p>
        {product.unit === null ? null : <p>{product.unit}</p>}
        {/* Today's price of that unit, a whole number of shillings (CAT-2); none while it has no unit or no price. */}
        {product.retail === null ? (
          <p className="text-muted-foreground">{t("noPrice")}</p>
        ) : (
          <p className="font-semibold">
            {formatMoney(new Decimal(product.retail))}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
