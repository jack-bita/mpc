"""apps/catalog/selectors.py — the catalog's reads that the services, the API and the reports share (03 §5).

tags_of(product): the tags a product carries now, the links switched on (CAT-1). CAT-3's list and CAT-4's form read it,
and the tests that change a product send it back as it is.
"""

from apps.catalog.models import Product, ProductTag, Tag


def tags_of(product: Product) -> list[Tag]:
    """The tags `product` carries: its links switched on, never those taken off (rule 7 keeps them, switched off). In
    group order, then by name, so a form shows them the same way each time. Read inside the product's shop."""
    carried = ProductTag.objects.filter(product_id=product.pk, is_on=True).values("tag_id")
    return list(Tag.objects.filter(pk__in=carried).order_by("group", "name"))
