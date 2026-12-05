# Written by hand on 2026-12-05 (CAT-3): the tools a search needs (03 §5.14). Two extensions, PostgreSQL's own add-ons:
# pg_trgm, which splits words into trigrams (three letters in a row) and tells how alike two texts are, with the
# index type a search uses (gin_trgm_ops); and unaccent, which takes accents off ("Ñgómbé" → "Ngombe"). Both are
# "trusted" since PostgreSQL 13: the database's owner may add them, no superuser needed (the demo's database on
# Render). Then the two functions of ours that fold words, lower case and no accents, for an index to hold
# (apps/core/search.py says why they exist). In core, not in catalog: contacts and sales will search too.
#
# The SQL is written here, not in a module: a migration runs the same way forever, and it is frozen once on main
# (rule 9). A change to the fold is a new function (core_fold_v2) in a new migration, and the indexes move to it.
# Undone, the functions are dropped first, then the extensions (Django's operations drop them only if they are
# there, and a PostgreSQL that still has an index over them refuses, as it should).

from django.contrib.postgres.operations import TrigramExtension, UnaccentExtension
from django.db import migrations

# - public.…: every name in full, so the functions never look anything up through the search_path, which a
#   restore (pg_restore) or an index's upkeep (PostgreSQL 17+) sets empty.
# - RETURN …: an SQL-standard body, read and bound once, when the function is made; a body in quotes ($$ … $$) would
#   be read again at every call, through the search_path of that moment.
# - 'public.unaccent'::regdictionary: the dictionary named in full, so the two-argument unaccent() reads no setting.
# - IMMUTABLE: the promise an index needs (the same answer for the same input, forever). STRICT: an empty (NULL)
#   text folds to NULL without a call. PARALLEL SAFE: PostgreSQL may run it in several workers at once.
# - array_prepend puts the name before the other words, and array_to_string joins them with single spaces: an
#   empty list leaves the name alone, with no space hanging after it. A varchar[] column is taken as text[].
FUNCTIONS = """
CREATE FUNCTION public.core_fold(words text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    RETURN pg_catalog.lower(public.unaccent('public.unaccent'::regdictionary, words));

CREATE FUNCTION public.core_search_words(name text, others text[]) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    RETURN public.core_fold(pg_catalog.array_to_string(pg_catalog.array_prepend(name, others), ' '));
"""

DROP_FUNCTIONS = """
DROP FUNCTION public.core_search_words(text, text[]);
DROP FUNCTION public.core_fold(text);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_stored_files"),
    ]

    operations = [
        TrigramExtension(),
        UnaccentExtension(),
        migrations.RunSQL(sql=FUNCTIONS, reverse_sql=DROP_FUNCTIONS),
    ]
