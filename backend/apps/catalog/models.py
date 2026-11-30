"""apps/catalog/models.py — the catalog's tables: the units stock is counted in, and later the shop's products (02 §6).

A Unit is what a product's stock is counted in: kg, L, pcs or m (CAT-1). The four are the same in every shop, so the
table has no `shop` (T1's exception), and a migration writes them; a product will name its unit by the code ("kg"),
which is the row's key.
"""

from django.db import models


class UnitCode(models.TextChoices):
    # The four units, fixed (02 §6): the table's rule below and write_units (apps/catalog/services.py) both read this
    # list. A fifth is a card's decision, with a migration that changes the rule. The labels are for Django's own
    # pages only: screens take a unit's words from the word books, by its code (ADR-0040).
    KILOGRAM = "kg", "Kilogram"
    LITRE = "L", "Litre"
    PIECE = "pcs", "Piece"
    METRE = "m", "Metre"


class Unit(models.Model):
    # Not ShopScoped: every shop counts in the same four (T1's exception, NO_SHOP in backend/tests/sweep_lists.py), so
    # a plain model, read with Django's own manager. No id of its own: the code is the key, so a product's row says
    # "kg", readable in the database and on every laptop. Never changed and never deleted: a product will link to its
    # unit with PROTECT, and no service writes here but write_units.
    code = models.CharField(max_length=8, primary_key=True)

    class Meta:
        constraints = [
            # Only the four: a stray row would reach the laptops as a unit no screen has words for.
            models.CheckConstraint(
                condition=models.Q(code__in=UnitCode.values),
                name="catalog_unit_code_known",
                violation_error_code="unit.unknown",
            ),
        ]

    def __str__(self) -> str:
        return self.code
