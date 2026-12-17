// tags-screen.tsx — Lebo za duka, at /products/tags/: the shop's Lebo (CAT-10), opened from Bidhaa, under its search
// box, and from Bidhaa mpya's "Duka bado halina lebo.":
//
//   ←  Lebo za duka
//      Wateja wakitafuta neno la lebo, wanapata bidhaa zake.
//   Mnyama     Kuku          chicken, poultry
//              Ng'ombe       cattle, cow
//   Matumizi   Kupe          dawa ya kupe, tick
//              Minyoo
//   Chapa      Hakuna bado.
//   Aina       Madini        mineral
//
// A lebo is a word stuck on products so the search finds them together: "dawa ya kupe" finds every product carrying
// Kupe (CAT-3, CAT-7). One card per group, always all four, in the books' order (TAG_GROUPS), so a shop sees where a
// new word would go; each lebo by its name, A to Z as the server sends them, then the other words customers say for
// it, and its Badilisha. + Ongeza lebo at the title row's far end. Each opens a Sheet (tag-sheets.tsx), shown only to
// whoever may; what it did goes on the page's one line, under the title (news-line.tsx).
//
// An office screen: it asks the server through the store of server answers (rule 5). A lebo is the whole shop's, so
// whoever works on a side sees every one, as Bidhaa mpya's form does; seeing them asks no key.
//
// "use client": it asks use-intl for words (use-client.test.ts), and calls the server.
"use client";

import { type ReactNode, useId } from "react";
import { useTranslations } from "use-intl";

import { ApiErrorAlert } from "@/components/api-error-alert";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/design/card";
import { PageHeader } from "@/components/design/page-header";
import { useWhoIsHere } from "@/features/people/who-is-here";

import { type NewsLine, useNewsLine } from "./news-line";
import {
  PRODUCTS_PAGE,
  type ShopTag,
  TAG_GROUPS,
  type TagGroup,
  useTags,
} from "./products";
import { useTagSheets } from "./tag-sheets";

export function TagsScreen() {
  const t = useTranslations("products");
  // The PIN login's book, for its "Subiri kidogo…", which the office says the same way.
  const loginWords = useTranslations("login");
  const who = useWhoIsHere();
  // Asked here, in the part always on the page, and its values handed down (frontend rules). The same read as Bidhaa
  // mpya's form, so a lebo added here is on the form at once.
  const here = who.data !== undefined;
  const tags = useTags(here);
  const waiting = who.isPending || (here && tags.isPending);
  const news = useNewsLine();

  return (
    <div className="grid max-w-2xl gap-6">
      {who.data && tags.data ? (
        <Shown tags={tags.data} news={news} />
      ) : (
        <PageHeader
          title={t("tagsPage.title")}
          intro={t("tagsPage.intro")}
          fallback={PRODUCTS_PAGE}
        />
      )}
      <p role="status" className={waiting ? "text-lg" : "sr-only"}>
        {waiting ? loginWords("waiting") : null}
      </p>
      {/* Not logged in, no network, or the server's own problem. */}
      <ApiErrorAlert error={who.error} />
      <ApiErrorAlert error={tags.error} />
    </div>
  );
}

/** The page once the Lebo are read: the title with + Ongeza lebo, the line, the four groups, and the Sheet. Its own
 * part, as the Sheets' buttons need the read's may_ answers. */
function Shown({
  tags,
  news,
}: {
  tags: NonNullable<ReturnType<typeof useTags>["data"]>;
  news: NewsLine;
}) {
  const t = useTranslations("products");
  const sheets = useTagSheets(tags, news);
  return (
    <>
      <PageHeader
        title={t("tagsPage.title")}
        intro={t("tagsPage.intro")}
        fallback={PRODUCTS_PAGE}
        action={sheets.addButton}
      />
      {news.element}
      {TAG_GROUPS.map((group) => (
        <Group
          key={group}
          group={group}
          tags={tags.tags.filter((tag) => tag.group === group)}
          changeButton={sheets.changeButton}
        />
      ))}
      {sheets.sheet}
    </>
  );
}

/** One group's card: its title, then each lebo, or "Hakuna bado.". A section named by its title, so a screen reader can
 * jump from group to group. */
function Group({
  group,
  tags,
  changeButton,
}: {
  group: TagGroup;
  tags: ShopTag[];
  changeButton: (tag: ShopTag) => ReactNode;
}) {
  const t = useTranslations("products");
  const title = useId();
  return (
    <section aria-labelledby={title}>
      <Card>
        <CardHeader>
          {/* The page's one h1 is its title; each group an h2 under it. */}
          <CardTitle id={title} role="heading" aria-level={2}>
            {t(`tagGroups.${group}`)}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {tags.length === 0 ? (
            <p className="text-muted-foreground">{t("tagsPage.none")}</p>
          ) : (
            // A list, so a screen reader says how many there are; role="list" written out, as on Bidhaa.
            <ul role="list" className="grid gap-3">
              {tags.map((tag) => (
                <li
                  key={tag.id}
                  className="flex items-center justify-between gap-3"
                >
                  <div className="grid gap-0.5">
                    {/* data-tag-name: what the tests read the row by. */}
                    <span data-tag-name className="font-semibold">
                      {tag.name}
                    </span>
                    {tag.synonyms.length > 0 ? (
                      <span className="text-muted-foreground">
                        {tag.synonyms.join(", ")}
                      </span>
                    ) : null}
                  </div>
                  {changeButton(tag)}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
