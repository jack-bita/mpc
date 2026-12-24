"""apps/inventory/api/serializers.py — how the shop's stock looks in the API (STK-10, 03 §5.10).

Thin (ADR-0015): they describe fields and check the shape of what the address asks; the reads are the selectors'.
Quantities travel as strings (rule 3), in the product's base unit. No buying price is in any answer here: it is behind
`cost.view`.

What *Mzigo* asks (StockQuery), and a page of what is left on a side (StockAnswer).
"""

from typing import Any

from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from apps.inventory.selectors import NameOrder

# How many products Panga offers to show at once (Jack, STK-10). A closed list: a size of a million, typed in the
# address, would read the whole shop in one answer.
PAGE_SIZES = (10, 20, 50, 100)
_SIZE_AT_FIRST = 20


class StockQuery(serializers.Serializer[Any]):
    # What of the stock, in the address (?side=…&q=kupe&order=za&size=50&page=2). Only the side has to be there.
    side = serializers.UUIDField(help_text="Whose shelf: one of the sides the person sees.")
    # As Bidhaa's search box: a product's name holds 100 letters at most.
    q = serializers.CharField(
        required=False,
        default="",
        allow_blank=True,
        max_length=100,
        help_text="A product's name, other name, or a name or synonym of a tag it carries; case and accents ignored.",
    )
    order = serializers.ChoiceField(choices=NameOrder.choices, default=NameOrder.A_TO_Z, help_text="By name.")
    size = serializers.ChoiceField(choices=PAGE_SIZES, default=_SIZE_AT_FIRST, help_text="How many products a page.")
    page = serializers.IntegerField(
        min_value=1, default=1, help_text="Which page, from 1; past the end, the last one is answered."
    )


class CountedUnitSerializer(serializers.Serializer[Any]):
    # A kipimo as far as counting stock goes: what stockText (frontend/src/lib/stock-words.ts) writes "mifuko 26" from.
    factor = serializers.DecimalField(max_digits=14, decimal_places=3, help_text="Base units in one: 50 kg in a bag.")
    word_one = serializers.CharField(help_text='Its word for one: "mfuko".')
    word_many = serializers.CharField(help_text='Its word for many: "mifuko".')
    is_weighed = serializers.BooleanField(help_text="Sold by the scale, with decimals: a kilo.")
    is_default = serializers.BooleanField(help_text="The counter's first pick.")


class StockRowSerializer(serializers.Serializer[Any]):
    # One product of the list (StockRow, apps/inventory/selectors.py).
    id = serializers.UUIDField()
    name = serializers.CharField()
    sold_here = serializers.BooleanField(
        help_text="False when the side sells it no more, or the shop has stopped it, and some is still on the shelf."
    )
    base_unit = serializers.CharField(help_text="The unit the quantity is in: kg, L, pcs or m.")
    units = CountedUnitSerializer(many=True, help_text="The vipimo it is sold in now, the first pick first.")
    # Wider than a total's own 14 digits, as it is a product's lots added up: past its width DRF raises.
    quantity = serializers.DecimalField(
        max_digits=20, decimal_places=3, help_text="What is left, in the base unit; below 0 when more was sold."
    )
    lots = serializers.IntegerField(help_text="How many lots the shelf holds some of; 0 for a product without lots.")
    first_expiry = serializers.DateField(
        allow_null=True, help_text="The nearest date among those lots; none when no lot's date is known."
    )


# many=False, as for Mauzo's totals (apps/sales/api/serializers.py): the answer is one object, though the route's action
# is `list`.
@extend_schema_serializer(many=False)
class StockAnswer(serializers.Serializer[Any]):
    # A page of what is left on the side asked about, with the shop's today, by which the page says a lot has expired.
    today = serializers.DateField()
    count = serializers.IntegerField(source="stock.count", help_text="How many products in all, on every page.")
    page = serializers.IntegerField(source="stock.page")
    pages = serializers.IntegerField(source="stock.pages")
    size = serializers.IntegerField()
    close = serializers.BooleanField(
        source="stock.close",
        help_text="True when nothing held the typed text, and these products only come close to it.",
    )
    rows = StockRowSerializer(source="stock.rows", many=True)
