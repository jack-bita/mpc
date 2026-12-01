"""apps/catalog/selectors.py — the catalog's reads that the services, the API and the reports share (03 §5).

tags_of(product): the tags a product carries now, the links switched on (CAT-1). CAT-3's list and CAT-4's form read it,
and the tests that change a product send it back as it is.

price_on(unit, day): a selling unit's price on a day (CAT-2), the one rule of which row counts. A sale's server check
(SALE-2) and CAT-5's page read it; the laptops pick the same way from their copy (CAT-6).
"""

import datetime as dt

from apps.catalog.models import Price, Product, ProductTag, SellingUnit, Tag


def tags_of(product: Product) -> list[Tag]:
    """The tags `product` carries: its links switched on, never those taken off (rule 7 keeps them, switched off). In
    group order, then by name, so a form shows them the same way each time. Read inside the product's shop."""
    carried = ProductTag.objects.filter(product_id=product.pk, is_on=True).values("tag_id")
    return list(Tag.objects.filter(pk__in=carried).order_by("group", "name"))


def price_on(unit: SellingUnit, day: dt.date) -> Price | None:
    """The price of `unit` on `day`, a shop's day: the latest row that has started by then, and of two rows on one day,
    the one written last, so a typo fixed this morning reads the fix (02 §6, 03 §9). None when no price has started: a
    unit with no price is never given a guessed one. Read inside the unit's shop. The same order as get_setting's
    (apps/shops/selectors.py): the day, then when the row was written, then its id, which is time-ordered (UUIDv7), for
    two rows written in the same instant."""
    rows = Price.objects.filter(selling_unit_id=unit.pk, effective_from__lte=day)
    return rows.order_by("-effective_from", "-created_at", "-id").first()
