"""apps/sales/api/serializers.py — how the shop's sales look in the API (SALE-17, 03 §5.10).

Thin (ADR-0015): they describe fields and check the shape of what the address asks; the sums are the selectors'. Money
travels as strings (rule 3). No buying price and no profit is in any answer here: those are behind `cost.view`.

A period (SaleTotalsQuery), and what the shop sold in it (SaleTotalsAnswer). A day (DaySalesQuery), and each sale of it,
a row of the list (SaleRowSerializer). And one sale, whole, for its own page (SaleSerializer).
"""

import datetime as dt
from typing import Any

from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from apps.money.models import PaymentMethod
from apps.sales.selectors import RowsBy

# No shop's sales are older, as with a month of attendance: an earlier day is a slip of a typed address.
_FIRST_DAY = dt.date(2000, 1, 1)
# A year at most, a leap year's 366 days too: a row per day of more would be a list nobody reads.
_MOST_DAYS = dt.timedelta(days=366)


class SaleTotalsQuery(serializers.Serializer[Any]):
    # Which days, in the address (?first=2026-12-01&last=2026-12-31), both counted, and what a row stands for. The page
    # works a month's and a year's two ends out itself; the dates typed in its sheet are the ones a person can get
    # wrong, so those two mistakes have words of their own, beside Hadi.
    first = serializers.DateField(help_text="The first day, as 2026-12-01.")
    last = serializers.DateField(help_text="The last day, counted, as 2026-12-31.")
    by = serializers.ChoiceField(
        choices=RowsBy.choices, default=RowsBy.DAY, help_text="A row per day, or per month for a year."
    )

    def validate_first(self, value: dt.date) -> dt.date:
        if value < _FIRST_DAY:
            raise serializers.ValidationError("Days start from 2000-01-01.", code="invalid")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # English for the logs; the screens translate the code (ADR-0032).
        if attrs["last"] < attrs["first"]:
            raise serializers.ValidationError(
                {"last": ["The last day is before the first."]}, code="sale.days_backwards"
            )
        if attrs["last"] - attrs["first"] >= _MOST_DAYS:
            raise serializers.ValidationError({"last": ["At most a year of days."]}, code="sale.too_many_days")
        return attrs


class _SoldSerializer(serializers.Serializer[Any]):
    # How many sales, and what they came to: the same two of the whole, of a side and of a row.
    count = serializers.IntegerField(source="sold.count")
    # Wider than a sale's own 14 digits, as it is many sales added up: past its width DRF raises, and the page would
    # answer a server error in place of the sum.
    total = serializers.DecimalField(source="sold.total", max_digits=20, decimal_places=2)


class SideSoldSerializer(_SoldSerializer):
    id = serializers.UUIDField(source="side.pk")
    name = serializers.CharField(source="side.name")


class RowSoldSerializer(_SoldSerializer):
    date = serializers.DateField(help_text="The day, or the month's first day.")


# many=False, as for the settings' answer (apps/shops/api/serializers.py): the answer is one object, not a list,
# though the route's action is `list`. Without it the schema, and so the page's types, would promise a list of totals.
@extend_schema_serializer(many=False)
class SaleTotalsAnswer(serializers.Serializer[Any]):
    # What the shop sold in the period, on the sides the person may see. Its two days again, as asked, and the shop's
    # today, by which the page stops › and knows whether a sale may still be on its way.
    first = serializers.DateField()
    last = serializers.DateField()
    today = serializers.DateField()
    count = serializers.IntegerField(source="totals.whole.count")
    total = serializers.DecimalField(source="totals.whole.total", max_digits=20, decimal_places=2)
    sides = SideSoldSerializer(source="totals.sides", many=True)
    rows = RowSoldSerializer(source="totals.rows", many=True, help_text="Newest first; only those that had a sale.")


class DaySalesQuery(serializers.Serializer[Any]):
    # Which day's sales, in the address (?day=2026-12-23). A list of one day, as a longer period shows its days.
    day = serializers.DateField(help_text="The day, on the shop's calendar, as 2026-12-23.")


class SoldProductSerializer(serializers.Serializer[Any]):
    # One product of a sale, in a few words: "Layers mash, mifuko 2". The unit's two words, and not one picked here: the
    # word goes with the count, and the app picks it as it does for the stock (formatStock). The product's name is
    # today's, as on every page: a receipt is found by its product after the owner mends a name's spelling.
    product = serializers.CharField(source="product.name")
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    word_one = serializers.CharField(source="selling_unit.word_one")
    word_many = serializers.CharField(source="selling_unit.word_many")


class SaleRowSerializer(serializers.Serializer[Any]):
    # One sale in the day's list: when it was made, who sold it, on which side, what, and what the customer paid. Names,
    # not ids: the page only shows them. The id opens the sale's own page.
    id = serializers.UUIDField()
    number = serializers.CharField(help_text="The receipt's number, as the laptop printed it.")
    made_at = serializers.DateTimeField(source="occurred_at", help_text="When it was made, by the laptop's clock.")
    by = serializers.CharField(source="created_by.display_name", help_text="The seller's nickname.")
    side = serializers.CharField(source="side.name")
    total = serializers.DecimalField(max_digits=14, decimal_places=2)
    lines = SoldProductSerializer(many=True)


class SaleLineSerializer(serializers.Serializer[Any]):
    # One line of the sale's page: the product, in which unit, how many, the price of one, and what the line came to.
    # The price is the one agreed that day, copied on the line (T4), whatever the price list says since; the names are
    # today's, as in the list. Not the floor nor the buying price: each is behind a key of its own (02 §5).
    product = serializers.CharField(source="product.name")
    unit = serializers.CharField(source="selling_unit.name", help_text='The unit\'s name: "Mfuko 50 kg".')
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="What one was sold for.")
    total = serializers.DecimalField(source="line_total", max_digits=14, decimal_places=2)


class SalePaymentSerializer(serializers.Serializer[Any]):
    # How much of a payment went to this sale, and how it came. A code, which the page says in words (ADR-0040).
    method = serializers.ChoiceField(source="payment.method", choices=PaymentMethod.choices)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class SaleSerializer(serializers.Serializer[Any]):
    # One sale, whole, as its own page shows it: what the customer's receipt says, and who sold it.
    id = serializers.UUIDField()
    number = serializers.CharField(help_text="The receipt's number, as the laptop printed it.")
    made_at = serializers.DateTimeField(source="occurred_at", help_text="When it was made, by the laptop's clock.")
    by = serializers.CharField(source="created_by.display_name", help_text="The seller's nickname.")
    side = serializers.CharField(source="side.name")
    total = serializers.DecimalField(max_digits=14, decimal_places=2)
    lines = SaleLineSerializer(many=True)
    payments = SalePaymentSerializer(source="allocations", many=True)
