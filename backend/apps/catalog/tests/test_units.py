"""apps/catalog/tests/test_units.py — the four units every shop counts its stock in (02 §6, CAT-1).

A unit is what a product's stock is counted in: pumba in kg, a dip in litres (L), syringes in pieces (pcs), rope in
metres (m). The list is the same in every shop, so the table has no `shop` (T1's exception, `NO_SHOP` in
backend/tests/sweep_lists.py), and a migration writes it, as a new server's database needs it before its first
product. The demo seed empties every table each morning (DATA-1) and writes the four again (`write_units`); its own
test, `test_seed_demo_keeps_every_row_the_migrations_made`, proves it.
"""

import pytest
from django.db import IntegrityError

from apps.catalog.models import Unit, UnitCode
from apps.catalog.services import write_units

pytestmark = pytest.mark.django_db

FOUR = {"kg", "L", "pcs", "m"}


def test_units_are_the_four_fixed_ones() -> None:
    # The migration wrote them before any test ran, so the database every test starts from holds what a new
    # server's would. The code's list says the same four: the service and the table's rule read it.
    assert set(Unit.objects.values_list("code", flat=True)) == FOUR
    assert set(UnitCode.values) == FOUR


def test_write_units_makes_them_again_once() -> None:
    # What the seed does after its wipe: from an empty table, the four. Run again, still four, not eight: the seed may
    # run twice in a day, and a unit's code is its key.
    Unit.objects.all().delete()

    write_units()
    write_units()

    assert sorted(Unit.objects.values_list("code", flat=True)) == sorted(FOUR)


def test_unit_must_be_one_of_the_four() -> None:
    # A fifth unit comes with a card and a migration that changes this rule, never as a stray row: a product counted in
    # "box" would reach every laptop as a unit no screen has words for.
    with pytest.raises(IntegrityError, match="catalog_unit_code_known"):
        Unit.objects.create(code="box")
