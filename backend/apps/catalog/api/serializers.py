"""apps/catalog/api/serializers.py — how the products look in the API (CAT-3, 03 §5.10).

Thin: they describe fields and check their shape. The products are found and read by the selectors
(apps/catalog/selectors.py). The list takes a search (ProductsQuery) and answers a box per product
(ProductLineSerializer). The shop's tags, a box each to tick on Bidhaa mpya's form (TagSerializer, CAT-4), and as
Lebo za duka shows them, each with its synonyms and version, with whether the person may add and change one
(ShopTagsSerializer, ShopTagSerializer); + Ongeza lebo (NewTagSerializer) and a lebo's Badilisha (ChangedTagSerializer)
as they are sent (CAT-10). One
product as its own page shows it (ProductSerializer, CAT-4), and Bidhaa mpya's form as it is sent
(NewProductSerializer, each kipimo a NewUnitSerializer, CAT-4). The page's Sheets (CAT-11): each side's row on it
(SideRowSerializer); + Ongeza kipimo (AddedUnitSerializer, a product found by ProductField), a kipimo's Badilisha
(ChangedUnitSerializer) and Fanya cha kwanza (VersionSerializer); + Weka upande (NewProductSideSerializer) and a
side's Badilisha (ChangedProductSideSerializer).
"""

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from apps.catalog.models import Product, SellingUnitStatus, Tag, TagGroup, UnitCode
from apps.catalog.selectors import products_sold_on
from apps.shops.api.fields import SideField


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
    photo = serializers.UUIDField(
        allow_null=True, help_text="The photo it shows, opened at products/{id}/photo/?photo=<this>; none for none."
    )


class TagSerializer(serializers.Serializer[Any]):
    # One of the shop's Lebo, as the form ticks it (CAT-4): its id, sent back with the product; its group, whose name a
    # screen takes from the word books (ADR-0040); and its name, as the shop typed it. Its synonyms stay on the server:
    # the form ticks a tag by its name, and the search reads them there (CAT-3). Lebo za duka's ShopTagSerializer
    # shows them (CAT-10).
    id = serializers.UUIDField()
    group = serializers.CharField(help_text="animal, use, brand or type.")
    name = serializers.CharField()


class ShopTagSerializer(TagSerializer):
    # One of the shop's Lebo as Lebo za duka shows it (CAT-10): what the form ticks, and the words customers say for it,
    # shown after its name, and the version its Badilisha sends back (02 §1). A product's page keeps TagSerializer, as
    # it shows only the names.
    synonyms = serializers.ListField(child=serializers.CharField(), help_text="The other words people say for it.")
    version = serializers.IntegerField()


# many=False, as for the settings' answer (apps/shops/api/serializers.py): the answer is one object, not a list,
# although the route's action is `list`. Without it the schema would describe a list of them, and the app's types would
# be wrong.
@extend_schema_serializer(many=False)
class ShopTagsSerializer(serializers.Serializer[Any]):
    # GET tags/ (ShopTags): every tag of the shop, for Bidhaa mpya's form and Lebo za duka, in one answer, and whether
    # the person may add one and change one, which the page reads to show its buttons.
    tags = ShopTagSerializer(many=True)
    may_add = serializers.BooleanField(help_text="Whether + Ongeza lebo would let this person through.")
    may_change = serializers.BooleanField(help_text="Whether a tag's Badilisha would let this person through.")


class NewTagSerializer(serializers.Serializer[Any]):
    # + Ongeza lebo's one Hifadhi (CAT-10). Thin, as the product's: a blank name or one its group has is the service's
    # to refuse (add_tag), beside the name; the group must be one of the four, never picked for the person.
    id = serializers.UUIDField(help_text="The tag's new id, made by the app (ADR-0007).")
    group = serializers.ChoiceField(choices=TagGroup.choices, help_text="animal, use, brand or type.")
    name = serializers.CharField(allow_blank=True)
    synonyms = serializers.ListField(
        child=serializers.CharField(allow_blank=True),
        required=False,
        default=list,
        help_text="The other words people say for it.",
    )


class ChangedTagSerializer(serializers.Serializer[Any]):
    # A lebo's Badilisha (CAT-10): its name and synonyms as they now read, and the version the page was read at, a
    # stale one refused 409 by editing(). No group: a word moved to another group is another tag (CAT-1), so one sent
    # is let go unread.
    version = serializers.IntegerField(help_text="The version the page was read at (02 §1).")
    name = serializers.CharField(allow_blank=True)
    synonyms = serializers.ListField(
        child=serializers.CharField(allow_blank=True), help_text="The other words people say for it."
    )


class SideSeenSerializer(serializers.Serializer[Any]):
    # A side the product is sold on that the person sees (SideSeen).
    id = serializers.UUIDField()
    name = serializers.CharField()


class PriceToComeSerializer(serializers.Serializer[Any]):
    # A kipimo's price that hasn't started yet (PriceToCome, CAT-5). Money as strings (ADR-0024).
    effective_from = serializers.DateField(help_text="The shop's day it starts on.")
    retail = serializers.DecimalField(max_digits=14, decimal_places=2)
    jumla = serializers.DecimalField(
        max_digits=14, decimal_places=2, allow_null=True, help_text="None: no jumla price."
    )
    floor = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True, help_text="None: no bargaining.")


class CostOnADaySerializer(serializers.Serializer[Any]):
    # A buying price per base unit, from its day (CostOnADay, CAT-5).
    effective_from = serializers.DateField(help_text="The shop's day it starts on.")
    cost = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="Per base unit: 1,100 a kg.")


class BuyingSerializer(serializers.Serializer[Any]):
    # The Bei ya kununua card (Buying, CAT-5), sent only to someone with cost.view.
    today = CostOnADaySerializer(allow_null=True, help_text="Today's buying price; null while none has started.")
    coming = CostOnADaySerializer(many=True, help_text="Those still to come, nearest day first.")


class UnitTodaySerializer(serializers.Serializer[Any]):
    # One kipimo with today's prices (UnitToday). Its size and money as strings, as every amount in the API is
    # (ADR-0024): the size with three decimals, as a quantity is kept, the money whole shillings (CAT-2).
    id = serializers.UUIDField()
    version = serializers.IntegerField(help_text="What its Sheet sends back (02 §1).")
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
    coming = PriceToComeSerializer(many=True, help_text="Its prices still to come, nearest day first (CAT-5).")


class SideRowSerializer(serializers.Serializer[Any]):
    # The product's row on one side the person sees (SideRow, CAT-11), switched off too. Its amounts as strings.
    id = serializers.UUIDField()
    version = serializers.IntegerField(help_text="What its Sheet sends back (02 §1).")
    side_id = serializers.UUIDField()
    side_name = serializers.CharField()
    sold_here = serializers.BooleanField(help_text="False: switched off, haiuzwi hapa.")
    shelf_label = serializers.CharField(allow_blank=True, help_text='Where it sits: "Rafu 2".')
    reorder_level = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        allow_null=True,
        help_text="Buy more once stock is down to this; none: no reminder.",
    )
    reorder_qty = serializers.DecimalField(
        max_digits=14, decimal_places=3, allow_null=True, help_text="How much to buy then; none: not said."
    )
    may_change = serializers.BooleanField(help_text="Whether the person holds product.manage on this side.")


class ProductSerializer(serializers.Serializer[Any]):
    # One product as its own page shows it (ProductInFull, CAT-4). A buying price only in `buying`, null for anyone
    # without cost.view on every side it is sold on (CAT-5, 02 §17).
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
    stopped_units = UnitTodaySerializer(many=True, help_text="Its stopped kipimo, in the order they were added.")
    side_rows = SideRowSerializer(many=True, help_text="Its row on each side the person sees, switched off too.")
    sides_to_put_on = SideSeenSerializer(
        many=True, help_text="The sides it has no row on where the person holds product.manage."
    )
    may_change = serializers.BooleanField(
        help_text="Whether the person may change, stop or bring it back: product.manage on every side it is sold on."
    )
    may_add_unit = serializers.BooleanField(
        help_text="Whether the person may add a kipimo with its price: product.manage and price.change on every side."
    )
    base_unit_fixed = serializers.BooleanField(help_text="Whether its base unit is kept, as a kipimo counts in it.")
    stopped_at = serializers.DateTimeField(allow_null=True, help_text="When it stopped being sold; null while sold.")
    stopped_reason = serializers.CharField(allow_null=True, help_text="Why it stopped being sold; null while sold.")
    photo = serializers.UUIDField(
        allow_null=True, help_text="The photo it shows, opened at products/{id}/photo/?photo=<this>; none for none."
    )
    may_change_prices = serializers.BooleanField(
        help_text="Whether the person may change its prices: price.change on every side it is sold on (CAT-5)."
    )
    buying = BuyingSerializer(
        allow_null=True, help_text="Its buying price, today's and to come; null without cost.view on every side."
    )
    may_set_cost = serializers.BooleanField(
        help_text="Whether the person may set its buying price: cost.view and price.change on every side (CAT-5)."
    )


# Bidhaa mpya's form, as it is sent (CAT-4). Thin: each field's shape, nothing more. Blank words, sizes of 0, prices out
# of order and a taken name are the service's to refuse (add_product_with_units), with the catalog's own codes beside
# each box: so the words' boxes allow blank here, or DRF would answer its general "blank" first. The ids are the app's
# (ADR-0007), so a form sent twice makes one product (CreateOnceMixin).


@extend_schema_field(serializers.UUIDField())
class TagField(serializers.PrimaryKeyRelatedField[Tag]):
    # One of the shop's tags, sent by its id: one of the visit's shop, or "not found" (does_not_exist), as SideField
    # finds a side. A tag is the whole shop's, so whoever sees a side may name any.
    def get_queryset(self) -> QuerySet[Tag]:
        # Read on each visit, inside the visit's open shop, through the guard, as SideField's.
        return Tag.objects.all()


class NewUnitSerializer(serializers.Serializer[Any]):
    # One kipimo of the form, with its price from today (NewUnit, apps/catalog/services.py). Sizes and money as strings
    # (ADR-0024): a size with three decimals at most, as a quantity is kept; money with two, which the service then
    # holds to whole shillings (price.retail_invalid).
    id = serializers.UUIDField(help_text="The kipimo's new id, made by the app (ADR-0007).")
    price_id = serializers.UUIDField(help_text="Its first price's new id, made by the app.")
    name = serializers.CharField(allow_blank=True, help_text="The counter's label: Mfuko 50 kg.")
    word_one = serializers.CharField(allow_blank=True, help_text='Its word for one: "mfuko".')
    word_many = serializers.CharField(allow_blank=True, help_text='Its word for many: "mifuko".')
    factor = serializers.DecimalField(max_digits=14, decimal_places=3, help_text="Base units in one: 50 kg in a bag.")
    is_weighed = serializers.BooleanField(required=False, default=False, help_text="Sold by the scale: a kilo.")
    retail = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="Its retail price from today.")
    jumla = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        default=None,
        help_text="Its jumla price from today; none: no jumla price.",
    )
    floor = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        default=None,
        help_text="Its lowest price from today; none: no bargaining.",
    )


@extend_schema_field(serializers.UUIDField())
class ProductField(serializers.PrimaryKeyRelatedField[Product]):
    # A product, sent by its id: one of the visit's shop sold on a side the person sees, as the route's own reads keep
    # to (ProductViewSet.base_rows). Any other id is "not found" (does_not_exist), another shop's and a hidden one
    # alike, so the answer never tells that it exists (03 §5.4). Whether the person may act on it is the service's.
    def get_queryset(self) -> QuerySet[Product]:
        # Read on each visit, inside the visit's open shop, through the guard, as SideField's.
        view = self.context["view"]
        return products_sold_on(Product.objects.all(), view.visible_sides(view.request))


class AddedUnitSerializer(NewUnitSerializer):
    # + Ongeza kipimo's one Hifadhi (CAT-11): the kipimo and its price from today, as one of Bidhaa mpya's, and the
    # product it is for. The ids are the app's (ADR-0007), so a Sheet sent twice makes one kipimo (CreateOnceMixin).
    product = ProductField(help_text="The product the kipimo is for.")


class ChangedUnitSerializer(serializers.Serializer[Any]):
    # A kipimo's Badilisha (CAT-11): every field its Sheet holds, as it now reads, and the version it opened on (02 §1),
    # a stale one refused 409. No size: it is kept as first written (P1), a wrong one is a new kipimo. No barcode
    # (scanning is Later: the route keeps it). `status` archived is Acha kipimo hiki, active again Rudisha. Blank words
    # and a taken name are the service's to refuse, with the catalog's codes beside each box.
    version = serializers.IntegerField(help_text="The version the Sheet opened on (02 §1).")
    name = serializers.CharField(allow_blank=True, help_text="The counter's label: Mfuko 50 kg.")
    word_one = serializers.CharField(allow_blank=True, help_text='Its word for one: "mfuko".')
    word_many = serializers.CharField(allow_blank=True, help_text='Its word for many: "mifuko".')
    is_weighed = serializers.BooleanField(help_text="Sold by the scale: a kilo.")
    status = serializers.ChoiceField(choices=SellingUnitStatus.choices, help_text="active, or archived: stopped.")


class NewProductSideSerializer(serializers.Serializer[Any]):
    # + Weka upande's one Hifadhi (CAT-11): the product on one more side, its shelf and when to buy more. The row's id
    # is the app's (ADR-0007), so a Sheet sent twice makes one row (CreateOnceMixin). The side is one the person sees
    # (SideField), the product one sold on a side they see (ProductField); the key on the side is the route's to ask.
    id = serializers.UUIDField(help_text="The row's new id, made by the app (ADR-0007).")
    product = ProductField(help_text="The product to put on the side.")
    side = SideField(help_text="The side to put it on.")
    shelf_label = serializers.CharField(allow_blank=True, max_length=20, help_text='Where it sits: "Rafu 4".')
    reorder_level = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        allow_null=True,
        help_text="Buy more once stock is down to this; none: no reminder.",
    )
    reorder_qty = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        required=False,
        allow_null=True,
        default=None,
        help_text="How much to buy then; none: not said.",
    )


class ChangedProductSideSerializer(serializers.Serializer[Any]):
    # A side's Badilisha (CAT-11): every field of the row, as it now reads, and the version its Sheet opened on (02 §1),
    # a stale one refused 409. `sold_here` false is Ondoa upande huu, true again Rudisha upande huu. The reorder amount,
    # which the Sheet doesn't show, comes back as the page gave it. A level below 0 and the last side switched off are
    # the service's to refuse, beside their boxes.
    version = serializers.IntegerField(help_text="The version the Sheet opened on (02 §1).")
    sold_here = serializers.BooleanField(help_text="False: switched off, haiuzwi hapa.")
    shelf_label = serializers.CharField(allow_blank=True, max_length=20, help_text='Where it sits: "Rafu 2".')
    reorder_level = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        allow_null=True,
        help_text="Buy more once stock is down to this; none: no reminder.",
    )
    reorder_qty = serializers.DecimalField(
        max_digits=14, decimal_places=3, allow_null=True, help_text="How much to buy then; none: not said."
    )


class VersionSerializer(serializers.Serializer[Any]):
    # What Fanya cha kwanza sends (CAT-11): only the version its Sheet opened on (02 §1), a stale one refused 409.
    version = serializers.IntegerField(help_text="The version the Sheet opened on (02 §1).")


class ChangedProductSerializer(serializers.Serializer[Any]):
    # Badilisha's one Hifadhi (CAT-9): every field the form holds, as it now reads, and the version the page was read
    # at (02 §1), a stale one refused 409 by editing(). Thin as the add's: blank words, a taken name and a base unit
    # kept are the service's to refuse (change_product), with the catalog's own codes beside each box. No barcodes
    # (scanning is Later: the route keeps them as they are), no sides and no kipimo (CAT-11's).
    version = serializers.IntegerField(help_text="The version the page was read at (02 §1).")
    name = serializers.CharField(allow_blank=True)
    other_names = serializers.ListField(
        child=serializers.CharField(allow_blank=True), help_text="The words customers say for it."
    )
    base_unit = serializers.ChoiceField(choices=UnitCode.choices, help_text="What its stock is counted in.")
    tags = serializers.ListField(child=TagField(), help_text="Every tag it carries from now on.")
    tracks_batches = serializers.BooleanField()
    prescription_only = serializers.BooleanField()


class StoppedLineSerializer(serializers.Serializer[Any]):
    # One line of Zisizouzwa tena (StoppedLine, CAT-9).
    id = serializers.UUIDField()
    name = serializers.CharField()
    sides = serializers.ListField(
        child=serializers.CharField(), help_text="The names of the sides it was sold on that the person sees."
    )
    stopped_at = serializers.DateTimeField(allow_null=True, help_text="When it stopped being sold.")
    stopped_reason = serializers.CharField(allow_null=True, help_text="Why it stopped being sold.")


class ProductPhotoQuery(serializers.Serializer[Any]):
    # What a product's photo's address carries for its GET (CAT-8): the photo's id, as the page and the box read it.
    # Given, the answer is that photo only while the product still shows it, and the browser may keep it, as those bytes
    # never change under that id. Left out, the photo it shows now, never kept, as it may be another tomorrow.
    photo = serializers.UUIDField(
        required=False, default=None, help_text="The photo's id, as the product's answer names it; kept by the browser."
    )


class RemoveProductPhotoSerializer(serializers.Serializer[Any]):
    # What Ondoa picha sends (CAT-8): which photo, the one the page shows, so that a tap held up by a slow network never
    # takes off a newer one; and why (T3), kept on the photo's row. A blank reason is let through, so the service
    # refuses it with its own code, product.reason_required, beside the Sheet's box. 500 characters at most, as the
    # photo's row keeps.
    photo = serializers.UUIDField(help_text="The photo the page shows.")
    reason = serializers.CharField(max_length=500, allow_blank=True)


class NewPriceSerializer(serializers.Serializer[Any]):
    # One kipimo's row of Badilisha bei (NewPrice, CAT-5). Money as strings with two decimals at most (ADR-0024), which
    # the service then holds to whole shillings (price.retail_invalid). The kipimo by its id alone: whether it is this
    # product's, and sent once, is the service's to say beside the row (price.unit_unknown, price.unit_twice).
    unit = serializers.UUIDField(help_text="Which kipimo of the product.")
    price_id = serializers.UUIDField(help_text="Its new price's id, made by the app (ADR-0007).")
    retail = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="Its retail price from the day.")
    jumla = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        default=None,
        help_text="Its jumla price from the day; none: no jumla price.",
    )
    floor = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        default=None,
        help_text="Its lowest price from the day; none: no bargaining.",
    )


# The most prices one Badilisha bei sends: far more vipimo than any product has (a bag, a half, a kilo).
MOST_PRICES = 100


class ChangedPricesSerializer(serializers.Serializer[Any]):
    # What Badilisha bei sends (CAT-5): one day, one note, and the vipimo whose prices changed. An empty list is let
    # through, so the service says it in its own words (price.none_sent). The note's 200 characters, as a price row
    # keeps. At most MOST_PRICES rows, refused by the list's length before any is read (CAT-5's review): a product
    # has a few vipimo, and a huge body would build a huge answer, a mistake per row.
    effective_from = serializers.DateField(help_text="The shop's day the prices start on: today or a day to come.")
    note = serializers.CharField(
        max_length=200, allow_blank=True, required=False, default="", help_text="Why: Bei mpya ya msambazaji."
    )
    prices = serializers.ListField(child=NewPriceSerializer(), allow_empty=True, max_length=MOST_PRICES)


class NewCostSerializer(serializers.Serializer[Any]):
    # What Bei ya kununua's Sheet sends (CAT-5): the buying price per base unit from a day, with its new id under `id`,
    # as every row the app makes names it (ADR-0007).
    id = serializers.UUIDField(help_text="The buying price's new id, made by the app (ADR-0007).")
    cost = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="Per base unit: 1,180 a kg.")
    effective_from = serializers.DateField(help_text="The shop's day it starts on: today or a day to come.")


class PriceRowSerializer(serializers.Serializer[Any]):
    # One row of Historia ya bei's prices (CAT-5): a Price, with its kipimo's name and its setter's, as the page shows
    # them. The setter null for the system (the seed, an import): the page says Mfumo. Money as strings (ADR-0024).
    id = serializers.UUIDField()
    effective_from = serializers.DateField(help_text="The shop's day it starts on.")
    unit_name = serializers.CharField(source="selling_unit.name", help_text='Its kipimo: "Mfuko 50 kg".')
    retail = serializers.DecimalField(max_digits=14, decimal_places=2)
    jumla = serializers.DecimalField(
        max_digits=14, decimal_places=2, allow_null=True, help_text="None: no jumla price."
    )
    floor = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True, help_text="None: no bargaining.")
    note = serializers.CharField(allow_blank=True, help_text="Why it changed; empty for none.")
    set_by = serializers.CharField(
        source="created_by.display_name", allow_null=True, help_text="Who set it; null for the system (Mfumo)."
    )
    created_at = serializers.DateTimeField(help_text="When it was set.")


class CostRowSerializer(serializers.Serializer[Any]):
    # One row of Historia ya bei's buying prices (CAT-5), sent only to someone with cost.view: a ProductCost, with
    # where it came from (typed, a delivery, the opening count, the import) and its setter's name.
    id = serializers.UUIDField()
    effective_from = serializers.DateField(help_text="The shop's day it starts on.")
    cost = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="Per base unit: 1,100 a kg.")
    # Not named `source`, which would hide DRF's own setting of that name on the serializer.
    came_from = serializers.CharField(source="source", help_text="manual, delivery, opening_count or import.")
    set_by = serializers.CharField(
        source="created_by.display_name", allow_null=True, help_text="Who set it; null for the system (Mfumo)."
    )
    created_at = serializers.DateTimeField(help_text="When it was set.")


class ProductReasonSerializer(serializers.Serializer[Any]):
    # What Acha kuuza and Rudisha send (CAT-9): the version the page was read at (02 §1), a stale one refused 409, and
    # why (T3), kept in the action's audit line. A blank reason is let through, so the service refuses it with its own
    # code, product.reason_required, beside the Sheet's box. 500 characters at most, as the audit line keeps.
    version = serializers.IntegerField(help_text="The version the page was read at (02 §1).")
    reason = serializers.CharField(max_length=500, allow_blank=True)


class NewProductSerializer(serializers.Serializer[Any]):
    # Bidhaa mpya's one Hifadhi: the product, the sides it starts on, its tags, and each kipimo with its price. A side
    # is found among those the person sees (SideField): another is "not found". Who may add it on those sides is the
    # service's question, with price.change too.
    id = serializers.UUIDField(help_text="The product's new id, made by the app (ADR-0007).")
    name = serializers.CharField(allow_blank=True)
    other_names = serializers.ListField(
        child=serializers.CharField(allow_blank=True),
        required=False,
        default=list,
        help_text="The words customers say for it.",
    )
    base_unit = serializers.ChoiceField(choices=UnitCode.choices, help_text="What its stock is counted in.")
    # Empty lists are let through, so the service says what is missing in its own words (product.side_required,
    # product.unit_required).
    sides = serializers.ListField(child=SideField(), allow_empty=True, help_text="The sides it starts on.")
    tags = serializers.ListField(child=TagField(), required=False, default=list, help_text="The tags it carries.")
    tracks_batches = serializers.BooleanField(required=False, default=False)
    prescription_only = serializers.BooleanField(required=False, default=False)
    units = NewUnitSerializer(many=True, allow_empty=True, help_text="Each kipimo, the first the default.")
