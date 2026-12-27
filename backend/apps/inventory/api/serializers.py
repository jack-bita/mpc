"""apps/inventory/api/serializers.py — how the shop's stock looks in the API (STK-10, 03 §5.10).

Thin (ADR-0015): they describe fields and check the shape of what the address asks; the reads are the selectors'.
Quantities travel as strings (rule 3), in the product's base unit. No buying price is in any answer here: it is behind
`cost.view`.

What *Mzigo* asks (StockQuery), a page of what is left on a side (StockAnswer), one product with what each side holds of
it and its lots (ProductStockSerializer), and the lots that expire soon (ExpiringAnswer, STK-11).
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


class LotLeftSerializer(serializers.Serializer[Any]):
    # One lot on one side's shelf (LotLeft). Its buying price is not here: cost.view.
    id = serializers.UUIDField()
    lot_number = serializers.CharField(help_text="As printed on the box.")
    expiry_date = serializers.DateField(allow_null=True, help_text="None when nobody could read it.")
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, help_text="What is left of it, never 0.")


class SideStockSerializer(serializers.Serializer[Any]):
    # What one side holds of the product (SideStock).
    id = serializers.UUIDField()
    name = serializers.CharField()
    sold_here = serializers.BooleanField(
        help_text="False when the side sells it no more, or the shop has stopped it, and some is still on the shelf."
    )
    # Wider than a total's 14 digits, as in a row of the list.
    quantity = serializers.DecimalField(max_digits=20, decimal_places=3)
    lots = LotLeftSerializer(many=True, help_text="The first to end on top, an unknown date last; empty without lots.")


class ProductStockSerializer(serializers.Serializer[Any]):
    # One product's own page (ProductStock), with the shop's today, by which the page says a lot has expired.
    id = serializers.UUIDField(source="stock.id")
    name = serializers.CharField(source="stock.name")
    today = serializers.DateField()
    base_unit = serializers.CharField(source="stock.base_unit", help_text="The unit every quantity here is in.")
    units = CountedUnitSerializer(source="stock.units", many=True, help_text="As in a row of the list.")
    quantity = serializers.DecimalField(
        source="stock.quantity", max_digits=20, decimal_places=3, help_text="The total of the sides below."
    )
    on_bidhaa = serializers.BooleanField(
        source="stock.on_bidhaa", help_text="Whether Bidhaa opens this product's page for the person asking."
    )
    sides = SideStockSerializer(source="stock.sides", many=True, help_text="The sides the person sees that have it.")


class ExpiringLotSerializer(serializers.Serializer[Any]):
    # One lot near its date or past it, on one side's shelf (ExpiringLot). Its buying price is not here: cost.view.
    id = serializers.UUIDField(help_text="The line's own: one lot on two sides is two lines.")
    product = serializers.UUIDField(help_text="Whose lot, for the way to its own page on Mzigo.")
    name = serializers.CharField(help_text="The product's name.")
    side = serializers.CharField(help_text="The name of the side whose shelf it stands on.")
    lot_number = serializers.CharField(help_text="As printed on the box.")
    expiry_date = serializers.DateField()
    days_left = serializers.IntegerField(
        help_text="From the shop's today to that date: 0 on the day itself, below 0 once it is over."
    )
    quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, help_text="What is left of it, in the base unit, always above 0."
    )
    base_unit = serializers.CharField(help_text="The unit the quantity is in: kg, L, pcs or m.")
    units = CountedUnitSerializer(many=True, help_text="As in a row of the list.")


class ExpiringAnswer(serializers.Serializer[Any]):
    # What expires soon on the sides the person sees (ExpiringLots), with the shop's today, as the other answers.
    today = serializers.DateField()
    count = serializers.IntegerField(source="soon.count", help_text="How many in all, more than the lines past 100.")
    rows = ExpiringLotSerializer(
        source="soon.rows", many=True, help_text="The nearest date on top, an expired one first; 100 at most."
    )
