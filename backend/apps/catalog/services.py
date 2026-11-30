"""apps/catalog/services.py — every write to the catalog's tables, one function per action (03 §5).

write_units puts the four units back (CAT-1). The migration writes them once on every new database; the demo seed's
wipe empties every table each morning, units too, so the seed calls this after it (DATA-1).
"""

from apps.catalog.models import Unit, UnitCode


def write_units() -> None:
    """Make sure the four units are there: the missing ones are written, the ones there are left as they are. One
    INSERT … ON CONFLICT DO NOTHING (`ignore_conflicts`), so running it twice changes nothing, and nothing is read
    first that another start could change in between.

    A test marked `django_db(transaction=True)` runs after tests that empty every table, units included (pytest-django
    runs those last, and Django empties the tables after each one): one that needs a unit calls this first."""
    Unit.objects.bulk_create([Unit(code=code) for code in UnitCode.values], ignore_conflicts=True)
