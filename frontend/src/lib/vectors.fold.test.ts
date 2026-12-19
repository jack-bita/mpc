// vectors.fold.test.ts — fold gives every answer in shared/test-vectors/fold.json, the same file
// backend/tests/test_vectors.py runs through PostgreSQL's core_fold (03 §5.14, CAT-7).
//
// The office's Bidhaa folds a search on the server; the counter folds it here, with no server to ask.
// If the two wrote one letter two ways, "ng’ombe" typed on a phone would be one word in the office and
// another at the counter. Each search then matches in its own way (src/offline/search.ts says how).
import { describe, expect, it } from "vitest";

import { casesIn } from "@/test/vectors";

import { fold } from "./fold";

interface FoldCase {
  name: string;
  typed: string;
  expect: string;
}

describe("the shared fold answers", () => {
  it.each(casesIn<FoldCase>("fold.json"))("$name", (vector) => {
    expect(fold(vector.typed)).toBe(vector.expect);
  });
});
