"""apps/catalog/api/serializers.py — how the products look in the API (CAT-3, 03 §5.10).

Thin: they describe fields and check their shape. The products are found and read by the selectors
(apps/catalog/selectors.py). The list takes a search (ProductsQuery) and answers a box per product
(ProductLineSerializer). The shop's tags, a box each to tick on Bidhaa mpya's form (TagSerializer, CAT-4).
"""

from typing import Any

from rest_framework import serializers


class ProductsQuery(serializers.Serializer[Any]):
    # What was typed in Bidhaa's search box, in the address (?q=kupe). Blank or left out: every product the person
    # sees. 100 letters at most, as a product's name holds (Product.name): longer is refused beside its name (400
    # max_length), never searched. The spaces around it are trimmed, as a search ignores them.
    q = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=100,
        help_text="A product's name, other name, or a name or synonym of a tag it carries; case and accents ignored.",
    )


class ProductLineSerializer(serializers.Serializer[Any]):
    # One box of the list (ProductLine, apps/catalog/selectors.py). Money as a string, as every amount in the API is,
    # so no float ever holds it (ADR-0024); whole shillings, as a price is (CAT-2).
    id = serializers.UUIDField()
    name = serializers.CharField()
    other_names = serializers.ListField(child=serializers.CharField(), help_text="The words customers say for it.")
    sides = serializers.ListField(
        child=serializers.CharField(), help_text="The names of the sides it is sold on that the person sees."
    )
    unit = serializers.CharField(allow_null=True, help_text="Its default selling unit's name; none while it has none.")
    retail = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        allow_null=True,
        help_text="That unit's retail price today; none while it has no unit, or no price has started.",
    )


class TagSerializer(serializers.Serializer[Any]):
    # One of the shop's Lebo, as the form ticks it (CAT-4): its id, sent back with the product; its group, whose name a
    # screen takes from the word books (ADR-0040); and its name, as the shop typed it. Its synonyms stay on the server:
    # the form ticks a tag by its name, and the search reads them there (CAT-3). CAT-10's page shows them.
    id = serializers.UUIDField()
    group = serializers.CharField(help_text="animal, use, brand or type.")
    name = serializers.CharField()
