"""apps/catalog/api/serializers.py — how the products look in the API (CAT-3, 03 §5.10).

Thin: they describe fields and check their shape. The products are found and read by the selectors
(apps/catalog/selectors.py). The list takes a search (ProductsQuery) and answers a box per product
(ProductLineSerializer). The shop's tags, a box each to tick on Bidhaa mpya's form (TagSerializer, CAT-4). One
product as its own page shows it (ProductSerializer, CAT-4).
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


class SideSeenSerializer(serializers.Serializer[Any]):
    # A side the product is sold on that the person sees (SideSeen).
    id = serializers.UUIDField()
    name = serializers.CharField()


class UnitTodaySerializer(serializers.Serializer[Any]):
    # One active kipimo with today's prices (UnitToday). Its size and money as strings, as every amount in the API is
    # (ADR-0024): the size with three decimals, as a quantity is kept, the money whole shillings (CAT-2).
    id = serializers.UUIDField()
    name = serializers.CharField(help_text='The counter\'s label: "Mfuko 50 kg".')
    word_one = serializers.CharField(help_text='Its word for one: "mfuko".')
    word_many = serializers.CharField(help_text='Its word for many: "mifuko".')
    factor = serializers.DecimalField(max_digits=14, decimal_places=3, help_text="Base units in one: 50 kg in a bag.")
    is_weighed = serializers.BooleanField(help_text="Sold by the scale, with decimals: a kilo.")
    is_default = serializers.BooleanField(help_text="The counter's first pick.")
    retail = serializers.DecimalField(
        max_digits=14, decimal_places=2, allow_null=True, help_text="Today's retail price; none while none has started."
    )
    jumla = serializers.DecimalField(
        max_digits=14, decimal_places=2, allow_null=True, help_text="Today's jumla price; none: no jumla price."
    )
    floor = serializers.DecimalField(
        max_digits=14, decimal_places=2, allow_null=True, help_text="Today's lowest price; none: no bargaining."
    )


class ProductSerializer(serializers.Serializer[Any]):
    # One product as its own page shows it (ProductInFull, CAT-4). Never a buying price (02 §17).
    id = serializers.UUIDField()
    version = serializers.IntegerField(help_text="What an edit sends back (02 §1).")
    name = serializers.CharField()
    other_names = serializers.ListField(child=serializers.CharField(), help_text="The words customers say for it.")
    base_unit = serializers.CharField(help_text="What its stock is counted in: kg, L, pcs or m.")
    tracks_batches = serializers.BooleanField(help_text="Kept by batch, with an expiry date (drugs).")
    prescription_only = serializers.BooleanField(help_text="Sold only on a vet's or a doctor's paper.")
    status = serializers.CharField(help_text="active or archived.")
    sides = SideSeenSerializer(many=True, help_text="The sides it is sold on that the person sees.")
    tags = TagSerializer(many=True)
    units = UnitTodaySerializer(many=True, help_text="Its active kipimo, the default first.")
