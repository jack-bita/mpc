// fold.ts — writes a search's words in one plain form on the laptop: lower case, the accents taken off
// (03 §5.14, ADR-0026, CAT-7). The TypeScript twin of core_fold in PostgreSQL (backend/apps/core/search.py):
// both pass shared/test-vectors/fold.json, so the counter's search and the office's Bidhaa read a word's
// letters alike. How each then matches is its own (src/offline/search.ts).
//
// Folding changes letters and nothing else: spaces, signs, numbers and plain apostrophes stay as typed.
// Splitting a text into words is the search's own job (src/offline/search.ts). Four signs are the
// exception: a phone's keyboard types a curly apostrophe (’ ‘) or a long dash (– —) by itself, in place
// of the plain one, and PostgreSQL's unaccent makes them plain, so this must too, or "ng’ombe" typed on
// a phone would miss "ng'ombe". unaccent changes many more characters (2,661), which no shop in Tanzania
// types: copying them all would weigh on the counter for nothing (fold.json says which).

/** "KUPE" → "kupe", "Ñgómbé" → "ngombe", "Ng’ombe" → "ng'ombe". */
export function fold(text: string): string {
  // The phone's four signs first, while they are still themselves.
  const plainSigns = text.replace(/[’‘]/g, "'").replace(/[–—]/g, "-");
  const small = plainSigns.toLowerCase();
  // NFD writes "ó" as two characters, "o" and the accent alone, so the accent can be taken off by itself.
  const split = small.normalize("NFD");
  // \p{M}: any mark (an accent, a cedilla, a tilde). The u flag lets a regex read Unicode's kinds.
  return split.replace(/\p{M}/gu, "");
}
