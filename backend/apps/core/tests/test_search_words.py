"""apps/core/tests/test_search_words.py — the fold a search compares words with (core's 0004, apps/core/search.py;
03 §5.14, CAT-3).

    "Ng'ombe KUPE"                     → "ng'ombe kupe"      lower case
    "Ñgómbé"                           → "ngombe"            accents off
    "Pumba ya Mahindi", ["Bran"]       → "pumba ya mahindi bran"

The words a row holds and the text someone types are folded by the same function, so "KUPE" meets "kupe". An index
may hold the fold's answers only if PostgreSQL is promised the same answer forever (IMMUTABLE), and that promise is
only honest if no setting reaches the function: the last two tests hold it to both. Fake data only: the repo is
public.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.db.models import Value

from apps.core.search import Fold, SearchWords

pytestmark = pytest.mark.django_db


def _one(sql: str, *params: str | list[str]) -> object:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        row = cursor.fetchone()
    assert row is not None
    return row[0]


@pytest.mark.parametrize(
    ("typed", "folded"),
    [
        ("Ng'ombe KUPE", "ng'ombe kupe"),
        ("Ñgómbé", "ngombe"),
        ("Café Ïvermectin", "cafe ivermectin"),
        ("50% _kg_", "50% _kg_"),
    ],
    ids=["case", "accents", "both", "signs_kept"],
)
def test_fold_ignores_case_and_accents(typed: str, folded: str) -> None:
    # The signs stay as typed: % and _ are letters to a search (CAT-3 escapes them where they would mean "any").
    assert _one("SELECT core_fold(%s)", typed) == folded


def test_search_words_join_name_and_other_names() -> None:
    # One text per row, the name first, one space between words, so a search reads every word a customer may say.
    assert (
        _one("SELECT core_search_words(%s, %s::varchar[])", "Pumba ya Mahindi", ["Bran", "Pumba"])
        == "pumba ya mahindi bran pumba"
    )
    # No other names: the name alone, with no space left hanging after it.
    assert _one("SELECT core_search_words(%s, %s::varchar[])", "Ñgómbé Dip", []) == "ngombe dip"


def test_the_python_side_calls_the_same_functions() -> None:
    # Fold and SearchWords are how a query or an index names the two functions. Django's own ContentType is read only
    # because every database holds its rows after the migrations, with no shop to open first, and core may import no
    # app above it, its tests included (import-linter).
    typed = Fold(Value("KÜPE"))
    words = SearchWords(Value("Dawa ya KUPE"), Value(["Tick"]))
    row = ContentType.objects.annotate(typed=typed, words=words).values("typed", "words").first()
    assert row == {"typed": "kupe", "words": "dawa ya kupe tick"}


def test_search_words_need_no_search_path() -> None:
    # The search_path is the list of schemas PostgreSQL looks in for a name written without one. Some moments set it
    # empty: a backup being restored (pg_restore), and since PostgreSQL 17 the upkeep of an index. If the fold found
    # unaccent through it, an index would break there. Its body names everything in full, bound when it was made.
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL search_path = pg_catalog")
        cursor.execute("SELECT public.core_search_words(%s, ARRAY[%s])", ["ÑGÓMBÉ", "Café"])
        row = cursor.fetchone()
    assert row == ("ngombe cafe",)


def test_search_functions_are_immutable() -> None:
    # 'i' is IMMUTABLE, the promise an index needs; PostgreSQL's own unaccent() is 's' (STABLE): why ours exist.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT proname, provolatile FROM pg_proc WHERE proname IN ('core_fold', 'core_search_words', 'unaccent')"
            " ORDER BY proname, provolatile"
        )
        found = cursor.fetchall()
    assert ("core_fold", "i") in found
    assert ("core_search_words", "i") in found
    assert ("unaccent", "s") in found
