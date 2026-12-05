"""apps/core/search.py — the words a search compares, folded the same way on both sides (03 §5.14, CAT-3).

A search compares what someone typed with the words a row holds, and both are written alike first: "KUPE" as
"kupe", "Ñgómbé" as "ngombe". That is folding: lower case, the accents taken off (PostgreSQL's unaccent). Two
functions of ours in PostgreSQL do it, made by core's migration 0004:

- core_fold(text): one text, folded. The typed text goes through it.
- core_search_words(name, others): a row's name and its list of other words (a product's other names, a tag's
  synonyms) joined with spaces, then folded. A row's words go through it, and a trigram index holds its answer.

Why functions of our own: an index may hold only what a function marked IMMUTABLE gives (the same answer for the
same input, forever), and PostgreSQL's unaccent() and array_to_string() are marked STABLE, as a setting could change
their answer (unaccent finds its dictionary through the search_path). Ours name the dictionary in full
(public.unaccent), and their bodies are bound when they are made (an SQL-standard body, RETURN …), so no setting
reaches them, and their IMMUTABLE is honest. One thing can still change their answer: a PostgreSQL major upgrade may
change unaccent's rules or lower(), so the indexes over them are built again then (REINDEX, 03 §5.14).

This file owns the two Python names a query or an index calls them by. Migrations import them (catalog's indexes),
so they are never moved or renamed: an old migration would no longer load.
"""

from django.db.models import Func, TextField


class Fold(Func):
    # Fold(Value("KUPE")) is core_fold('KUPE'), which is 'kupe'. The typed text is folded inside PostgreSQL, by the
    # very function the words were, never in Python: two foldings written twice could drift apart.
    function = "core_fold"
    arity = 1
    output_field = TextField()


class SearchWords(Func):
    # SearchWords("name", "other_names") is core_search_words(name, other_names): one row's words in one text. An
    # index over this expression holds the text's trigrams, and a query can use it only if it names the very same
    # expression, so the index and the query both take it from here.
    function = "core_search_words"
    arity = 2
    output_field = TextField()
