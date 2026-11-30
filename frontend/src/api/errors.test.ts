// errors.test.ts — every code a screen may show has a sentence in both word books, and a failed call is
// shown in the shop's words (UI-2, ADR-0040).
//
// The codes are listed in shared/error-codes.json, under `sentences`, beside the answer books (CORE-8): one list
// for both halves of the app, each group with a note of where its codes come from. backend/tests/test_error_codes.py
// fails on a code the server raises that the file doesn't hold. A card that adds a code adds it there, with its two
// sentences; the second test here fails until both books hold it, and the third on a sentence whose code isn't under
// `sentences`, or sits under `no_sentence`.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { createTranslator } from "use-intl/core";
import { describe, expect, it } from "vitest";

import type { Words } from "@/i18n/codes";
import { LANGUAGES, MESSAGES, type Language } from "@/i18n/language";
import { sentences } from "@/test/language";

import { apiErrorMessage, apiFieldMessages } from "./errors";
import { ApiRefusal, NoConnection } from "./refusal";

// The list's file, beside frontend/, read from the folder the tests run in, as src/test/vectors.ts reads the answer
// books: under jsdom, Vite turns new URL(…, import.meta.url) into a web address.
const LIST = resolve(process.cwd(), "../shared/error-codes.json");

interface CodeGroup {
  note: string;
  codes: string[];
}

// Every code under `sentences`, group after group.
const CODES_WITH_SENTENCES = (
  JSON.parse(readFileSync(LIST, "utf8")) as { sentences: CodeGroup[] }
).sentences.flatMap((group) => group.codes);

function wordsIn(language: Language): Words {
  // The same book a screen gets; onError throws, so a sentence that can't be filled in fails the test.
  const t = createTranslator({
    locale: language,
    messages: MESSAGES[language],
    onError: (error) => {
      throw error;
    },
  });
  return t as unknown as Words;
}

function refusal(code: string, extra: Partial<ApiRefusal["body"]> = {}) {
  return new ApiRefusal(400, {
    code,
    message: "",
    fields: {},
    params: {},
    ...extra,
  });
}

const swahili = wordsIn("sw");

describe("the word books", () => {
  it("hold no code twice on the list", () => {
    expect(new Set(CODES_WITH_SENTENCES).size).toBe(
      CODES_WITH_SENTENCES.length,
    );
  });

  it.each(LANGUAGES)(
    "%s: hold a sentence for every code on the list",
    (language) => {
      const book = sentences(MESSAGES[language]);
      const missing = CODES_WITH_SENTENCES.filter(
        (code) => !book.has(`errors.${code}`),
      );
      expect(missing).toEqual([]);
    },
  );

  it.each(LANGUAGES)(
    "%s: hold no sentence for a code off the list",
    (language) => {
      const listed = new Set(
        CODES_WITH_SENTENCES.map((code) => `errors.${code}`),
      );
      const extra = [...sentences(MESSAGES[language]).keys()].filter(
        (key) => key.startsWith("errors.") && !listed.has(key),
      );
      expect(extra).toEqual([]);
    },
  );
});

describe("apiErrorMessage", () => {
  it("shows a refusal in Swahili", () => {
    expect(apiErrorMessage(swahili, refusal("version_conflict"))).toBe(
      "Mtu mwingine amebadilisha hiki wakati huo huo. Fungua upya, kisha ujaribu tena.",
    );
  });

  it("shows the same refusal in English after the switch", () => {
    expect(apiErrorMessage(wordsIn("en"), refusal("version_conflict"))).toBe(
      "Someone else changed this at the same time. Reload it, then try again.",
    );
  });

  it("fills in a refusal's values, as its code's sentence asks", () => {
    // How a code's sentence is filled in is src/i18n/codes.test.ts's; here, that a refusal's params reach it.
    const locked = refusal("pin.locked", { params: { wait: 300 } });

    expect(apiErrorMessage(swahili, locked)).toBe(
      "PIN zimekosewa mara nyingi. Jaribu tena baada ya dakika 5.",
    );
  });

  it("says the server couldn't be reached when no answer came", () => {
    // What the client throws when fetch got no answer at all (client.ts).
    const dropped = new NoConnection(new TypeError("Failed to fetch"));

    expect(apiErrorMessage(swahili, dropped)).toBe(
      "Imeshindwa kufika kwenye seva. Angalia mtandao, kisha ujaribu tena.",
    );
  });

  it("doesn't blame the network for a bug", () => {
    // A bug in a screen throws a TypeError too, as fetch does when the network drops: only the client's
    // NoConnection means no answer came.
    const bug = new TypeError("ask is not a function");

    expect(apiErrorMessage(swahili, bug)).toBe("Kuna hitilafu. Jaribu tena.");
  });

  it("still says something for anything else that was thrown", () => {
    expect(apiErrorMessage(swahili, new Error("a bug"))).toBe(
      "Kuna hitilafu. Jaribu tena.",
    );
  });
});

describe("apiFieldMessages", () => {
  it("gives each wrong field the sentence for its first code", () => {
    const wrong = refusal("invalid", {
      fields: {
        name: ["blank"],
        "lines.1.quantity": ["required", "max_value"],
      },
    });

    expect(apiFieldMessages(swahili, wrong)).toEqual({
      name: "Sehemu hii haiwezi kuwa tupu.",
      "lines.1.quantity": "Jaza sehemu hii.",
    });
  });

  it("gives nothing when no field was wrong", () => {
    expect(apiFieldMessages(swahili, refusal("pin.wrong"))).toEqual({});
    expect(apiFieldMessages(swahili, new NoConnection(undefined))).toEqual({});
  });
});
