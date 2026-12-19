"""apps/catalog/models.py — the catalog's tables: the units stock is counted in, the shop's products and the sides each
sits on (02 §6).

A Unit is what a product's stock is counted in: kg, L, pcs or m (CAT-1). The four are the same in every shop, so the
table has no `shop` (T1's exception), and a migration writes them; a product names its unit by the code ("kg"), which
is the row's key.

A Product is one thing the shop sells, shared by its sides: one name, one price (spec §6), one base unit its stock is
counted in (S2). A ProductSide is the product on one side, with what is that side's own: whether it is sold there, its
shelf label, and when to buy more.

A Tag is one of the shop's words, in one of four groups, with its synonyms: Kupe (a use), so "dawa ya kupe" finds every
tick medicine (CAT-3, CAT-7). A ProductTag puts a tag on a product; taken off, it is switched off, never deleted.

A SellingUnit is a way of selling a product, its size counted in the product's base unit: Pumba ya mahindi, counted in
kg, sold as "Mfuko 50 kg" (50) and "Kilo" (1) (E1, CAT-2). Its size and its product are kept as first written (P1). A
Price is one of its dated prices, retail, jumla and floor, a ledger's row: a new price is a new row (rule 2, P2). A
ProductCost is a dated buying price per base unit, seen only with cost.view and never sent to a laptop (02 §6, §17).

Who may add or change any of them, or read a buying price, is apps/catalog/permissions.py's, on the product's sides (02
§6, Jack: B), asked by the services and by buying_price; the rules here are the ones the tables keep whoever writes, the
last guard (03 §5.6).
"""

from collections.abc import Collection
from decimal import Decimal

from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models
from django.db.models.functions import Floor, Lower

from apps.core.models import AppendOnly, Editable
from apps.core.search import SearchWords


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
    # "kg", readable in the database and on every laptop. Never changed and never deleted: a product links to its unit
    # with PROTECT (Product.base_unit), and no service writes here but write_units.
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


class ProductStatus(models.TextChoices):
    # 02 §6: active ⇄ archived. An archived product leaves the lists and the counters, and keeps its history: rule 7
    # never deletes one, as a sale's line or a count will name it. Who archived it, when and why are in the audit trail
    # (archive_product, apps/catalog/services.py).
    ACTIVE = "active", "Active"
    ARCHIVED = "archived", "Archived"


# Each column's own top, one above the largest number it holds: numeric(14,3) holds less than 10^11, numeric(14,2) less
# than 10^12. No real value reaches it, but NaN ("not a number") does: PostgreSQL's numeric holds NaN, and counts it
# above every number, its floor equal to itself, so NaN alone passes "above 0" and "whole", the rules of a size, a
# price and a buying price. "Below the top" refuses it. Django refuses NaN before any save (DecimalField), so only SQL
# typed by hand could send one: the last guard (03 §5.6). Not "<> NaN": Python's NaN is never equal to itself, so
# Django would see such a rule as changed at every makemigrations.
QUANTITY_TOP = Decimal("100000000000")
MONEY_TOP = Decimal("1000000000000")


def tidy_words(words: list[str]) -> list[str]:
    # A list of words a person types, as it is kept: each trimmed, the empty ones dropped, and a word kept once whatever
    # its letter case, the first spelling typed. The search ignores case (CAT-3, CAT-7), so "Bran" beside "bran" would
    # only be found twice. A product's other names and barcodes, and a tag's synonyms (CAT-1).
    kept: list[str] = []
    seen: set[str] = set()
    for word in words:
        word = word.strip()
        if word and word.casefold() not in seen:
            seen.add(word.casefold())
            kept.append(word)
    return kept


class Product(Editable):
    # One thing the shop sells (02 §6): "Chumvi ya ng'ombe", "Pumba". Editable (CORE-6), built on ShopScoped (CORE-2):
    # `id`, `shop`, who made it and when, who changed it last, and the `version` that keeps two people's edits apart.
    # The edit history's trigger in this table's migration keeps every old value (ADR-0036).

    # The shop's own word for it. blank=True: an empty name is still refused, by clean() with our own code
    # (product.name_blank) and by the database's rule below; without it, Django's own `blank` check would answer first,
    # with a second sentence for one mistake, as on a closure's name.
    name = models.CharField(max_length=100, blank=True)
    # The words customers say for it, in Swahili and English ("pumba", "bran"), which the search reads beside the name
    # (CAT-3, CAT-7). A PostgreSQL array: one column, read whole, as the product's form shows them together. An empty
    # box the form sent is dropped before any word is checked (tidy_words, in clean_fields); the inner blank=True says
    # the same to code that checks the field alone.
    other_names = ArrayField(models.CharField(max_length=100, blank=True), default=list, blank=True)
    # What its stock is counted in (S2): a bag of 50 kg is sold, 50 kg leave the stock. PROTECT: a unit a product
    # counts in never vanishes (rule 7). db_index=False: no list is read by unit, and a unit is never deleted, so
    # PROTECT never has to search this column. Kept once a selling unit, a buying price or a stock line counts in it
    # (product.base_unit_fixed, CAT-2's and STK-1's reviews).
    base_unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+", db_index=False)
    # The codes printed on its packets. Kept now, read when scanning comes (Later); until then nothing checks that two
    # products don't share one. Tidied as the other names are.
    barcodes = ArrayField(models.CharField(max_length=40, blank=True), default=list, blank=True)
    # Drugs with a lot number and an expiry date: every movement of its stock names a batch (S3, STK-1). Kept once its
    # stock has moved (product.batches_fixed, change_product).
    tracks_batches = models.BooleanField(default=False)
    # Sold only on a vet's or a doctor's paper (02 §6): the counter asks for it (SALE-3).
    prescription_only = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=ProductStatus, default=ProductStatus.ACTIVE)
    # The photo it shows now, on its page and its box on Bidhaa (CAT-8): Pumba's bag. Empty for none. A link to its
    # attachment, of the kind product_photo, which the database can't check through a foreign key: the photo services
    # do. PROTECT: nothing is deleted (rule 7); a replaced photo's row stays, saying who added it and who replaced it.
    # db_index=False: nothing looks a product up by its photo. editable=False: no form sets it; only its two services
    # do, which ask who may and keep the file with the row (set_product_photo, remove_product_photo).
    photo = models.ForeignKey(
        "control.Attachment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
        db_index=False,
    )

    class Meta(Editable.Meta):
        # Built on Editable.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2). full_clean
        # checks the same rules first, so a person gets a code, not a database error (ADR-0032).
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=ProductStatus.values),
                name="catalog_product_status_known",
                violation_error_code="product.status_unknown",
            ),
            models.CheckConstraint(
                condition=~models.Q(name=""),
                name="catalog_product_name_not_blank",
                violation_error_code="product.name_blank",
            ),
            # One active product per name in a shop, whatever the letter case: "Pumba" and "PUMBA" would be one product
            # to a seller searching, with two stocks and two prices. Only active rows, so an archived product frees its
            # name. Over the name in small letters (Lower), an expression, so Django uses this rule's own code; leads
            # with `shop`, as every index does. The message is there for the code's sake, as on Side's letter.
            models.UniqueConstraint(
                models.F("shop"),
                Lower("name"),
                condition=models.Q(status=ProductStatus.ACTIVE),
                name="catalog_product_name_unique",
                violation_error_code="product.name_taken",
                violation_error_message="Another product of this shop has this name.",
            ),
        ]
        indexes = [
            # The search's (CAT-3, 03 §5.14): the trigrams of each product's words, its name and other names
            # folded (SearchWords, apps/core/search.py), so "mahindi" is found anywhere in them without reading every
            # row. A GIN index ("generalised inverted"): as in a book's index, each trigram points to the rows that
            # hold it. It doesn't lead with `shop` (03 §9): only one more extension (btree_gin) could put it first,
            # and a key every row of the shop shares narrows nothing a word doesn't; the shop's filter is applied to
            # what it finds.
            GinIndex(OpClass(SearchWords("name", "other_names"), name="gin_trgm_ops"), name="catalog_product_search"),
        ]

    def __str__(self) -> str:
        return self.name

    def clean_fields(self, exclude: Collection[str] | None = None) -> None:
        # full_clean runs this first, each field's own checks, its length among them. The name is trimmed and the lists
        # tidied (tidy_words) before those checks, so the spaces a person typed around a word never count against its
        # length: a name of 100 letters typed with a space before and after is kept.
        self.name = (self.name or "").strip()
        self.other_names = tidy_words(self.other_names or [])
        self.barcodes = tidy_words(self.barcodes or [])
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        # full_clean runs this after each field's own checks and before the rules above. A name of spaces alone is ""
        # by now (clean_fields), and is refused here, beside its box (product.name_blank); filed under its field, the
        # rule that reads it is then skipped: one code, not two.
        super().clean()
        if not self.name:
            raise ValidationError({"name": ValidationError("A product needs a name.", code="product.name_blank")})

    def validate_constraints(self, exclude: Collection[str] | None = None) -> None:
        # full_clean runs this last, the rules in Meta. The name's rule is over Lower("name"), an expression, so Django
        # files its refusal for the whole row (`__all__`), which Bidhaa mpya's form would show with no box. Moved under
        # `name`, beside the box it is about, as add_product says it when two adds of one name race past this check
        # (CAT-4): one mistake, said one way. The row's other rules stay where Django files them.
        try:
            super().validate_constraints(exclude=exclude)
        except ValidationError as refused:
            errors = refused.error_dict
            for error in errors.pop(NON_FIELD_ERRORS, []):
                errors.setdefault("name" if error.code == "product.name_taken" else NON_FIELD_ERRORS, []).append(error)
            raise ValidationError(errors) from None


class ProductSide(Editable):
    # The product on one side (02 §6): the mineral lick on Dawa, shelf "Rafu 2"; the same lick on Vyakula, bought again
    # at 50 kg. Editable, as Product is. Made when the product is put on the side, and never deleted: taken off the
    # side, `sold_here` goes off and the row stays, with its history (rule 7).

    # T1: the product and the side belong to the row's shop; the services check it, as on PaymentAccountSide. PROTECT:
    # nothing is deleted (rule 7). db_index=False: the unique rule below indexes (shop, product, side).
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    side = models.ForeignKey("shops.Side", on_delete=models.PROTECT, related_name="+", db_index=False)
    # Whether the side's counter sells it. Off: taken off the side, which keeps the row and its history.
    sold_here = models.BooleanField(default=True)
    # Where it sits on this side: "Rafu 2". The search reads it too (CAT-7). Empty: no label.
    shelf_label = models.CharField(max_length=20, blank=True)
    # When to buy more, in the product's base unit: at 50 kg left, buy 200 kg. Quantities are exact decimals, 14 digits
    # with 3 after the point (ADR-0024). Empty: no reminder for this product on this side.
    reorder_level = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    reorder_qty = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)

    class Meta(Editable.Meta):
        constraints = [
            # One row per product and side: two would give the side two shelf labels and two reorder levels for one
            # product. The message is there for the code's sake, as on Side's letter.
            models.UniqueConstraint(
                fields=["shop", "product", "side"],
                name="catalog_productside_once",
                violation_error_code="product_side.taken",
                violation_error_message="This product is already on this side.",
            ),
            # 0 is "when it runs out"; below 0 never comes.
            models.CheckConstraint(
                condition=models.Q(reorder_level__gte=0),
                name="catalog_productside_reorder_level_not_negative",
                violation_error_code="product_side.reorder_level_negative",
            ),
            # Buying none at all is no order.
            models.CheckConstraint(
                condition=models.Q(reorder_qty__gt=0),
                name="catalog_productside_reorder_qty_above_zero",
                violation_error_code="product_side.reorder_qty_not_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_id} on {self.side_id}"

    def clean_fields(self, exclude: Collection[str] | None = None) -> None:
        # The shelf label, trimmed: " Rafu 2 " finds nothing a seller types. Before the field's own checks, as on a
        # product's name, so the spaces never count against its length.
        self.shelf_label = (self.shelf_label or "").strip()
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        # The reorder level below 0 and an amount of 0 or less, refused beside their boxes, each with its code: a side's
        # Sheet shows them there (CAT-11). Filed under its field, the rule in Meta that reads it is then skipped, so it
        # never speaks for the whole row (`__all__`) too, as on a selling unit's size. Only a number is compared: one
        # that isn't was refused by its field's own check, before this.
        super().clean()
        errors: dict[str, ValidationError] = {}
        level, amount = self.reorder_level, self.reorder_qty
        if isinstance(level, Decimal) and level.is_finite() and level < 0:
            errors["reorder_level"] = ValidationError(
                "The reorder level is 0 or more.", code="product_side.reorder_level_negative"
            )
        if isinstance(amount, Decimal) and amount.is_finite() and amount <= 0:
            errors["reorder_qty"] = ValidationError(
                "The amount to buy is above 0.", code="product_side.reorder_qty_not_positive"
            )
        if errors:
            raise ValidationError(errors)


class TagGroup(models.TextChoices):
    # The four kinds of word a shop tags its products with (02 §6): which animal it is for, what it is for, its brand,
    # and what kind of thing it is. A screen shows a group's name from the word books, by its code (ADR-0040).
    ANIMAL = "animal", "Animal"
    USE = "use", "Use"
    BRAND = "brand", "Brand"
    TYPE = "type", "Type"


class Tag(Editable):
    # One of the shop's words (02 §6): Ng'ombe, an animal; Kupe, a use. The whole shop's, not a side's: one list of
    # words serves both sides' searches. Editable, as Product is; never deleted (rule 7).

    group = models.CharField(max_length=10, choices=TagGroup)
    # The shop's own word. blank=True for clean()'s own code, as on a product's name.
    name = models.CharField(max_length=40, blank=True)
    # The other words people say for it, which the search reads as the tag itself: "ticks" finds what Kupe finds.
    # Tidied as a product's other names are.
    synonyms = ArrayField(models.CharField(max_length=40, blank=True), default=list, blank=True)

    class Meta(Editable.Meta):
        constraints = [
            # Only the four: a fifth would reach the laptops as a group no screen has words for.
            models.CheckConstraint(
                condition=models.Q(group__in=TagGroup.values),
                name="catalog_tag_group_known",
                violation_error_code="tag.group_unknown",
            ),
            models.CheckConstraint(
                condition=~models.Q(name=""),
                name="catalog_tag_name_not_blank",
                violation_error_code="tag.name_blank",
            ),
            # One tag per name in a group, whatever the letter case: Ng'ombe and NG'OMBE would split one word's products
            # in two. The same word may sit in two groups (Madini, a use and a type). Over the name in small letters, an
            # expression, so Django uses this rule's own code, as on a product's name.
            models.UniqueConstraint(
                models.F("shop"),
                models.F("group"),
                Lower("name"),
                name="catalog_tag_name_unique",
                violation_error_code="tag.name_taken",
                violation_error_message="Another tag of this group has this name.",
            ),
        ]
        indexes = [
            # The search's, as on a product (Product.Meta): a tag's name and synonyms, so "tick" finds Kupe, and through
            # it every product carrying Kupe (CAT-3).
            GinIndex(OpClass(SearchWords("name", "synonyms"), name="gin_trgm_ops"), name="catalog_tag_search"),
        ]

    def __str__(self) -> str:
        return f"{self.group}: {self.name}"

    def clean_fields(self, exclude: Collection[str] | None = None) -> None:
        # The name trimmed and the synonyms tidied before the fields' own checks, as a product's (Product.clean_fields).
        self.name = (self.name or "").strip()
        self.synonyms = tidy_words(self.synonyms or [])
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        # A name of spaces alone is "" by now, and refused beside its box, as a product's (Product.clean).
        super().clean()
        if not self.name:
            raise ValidationError({"name": ValidationError("A tag needs a name.", code="tag.name_blank")})

    def validate_constraints(self, exclude: Collection[str] | None = None) -> None:
        # The name's rule is over Lower("name"), an expression, so Django files its refusal for the whole row
        # (`__all__`). Moved under `name`, beside the box it is about, as Product.validate_constraints does: Lebo za
        # duka's Sheets say it beside Jina (CAT-10), as add_tag and change_tag do when two saves race past this check.
        try:
            super().validate_constraints(exclude=exclude)
        except ValidationError as refused:
            errors = refused.error_dict
            for error in errors.pop(NON_FIELD_ERRORS, []):
                errors.setdefault("name" if error.code == "tag.name_taken" else NON_FIELD_ERRORS, []).append(error)
            raise ValidationError(errors) from None


class ProductTag(Editable):
    # A tag on a product (02 §6): the mineral lick carries Ng'ombe and Madini. A row of its own, with a key to each, not
    # a list of tag ids inside the product: the database then knows every tag a product carries exists (PROTECT). Taken
    # off, `is_on` goes off and the row stays; put back, the same row is switched on. Editable, so its edit history
    # keeps who switched it and when (ADR-0036).

    # T1: the product and the tag belong to the row's shop; the services check it. PROTECT: nothing is deleted
    # (rule 7). db_index=False: the unique rule below indexes (shop, product, tag), and indexes lead with `shop`; the
    # search's question, which products carry a tag, has an index of its own below, (shop, tag) (CAT-3).
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    tag = models.ForeignKey(Tag, on_delete=models.PROTECT, related_name="+", db_index=False)
    is_on = models.BooleanField(default=True)

    class Meta(Editable.Meta):
        constraints = [
            # One row per product and tag: two would carry two switches that could disagree. The service switches the
            # one row back on instead of making another, so no person meets this rule.
            models.UniqueConstraint(
                fields=["shop", "product", "tag"],
                name="catalog_producttag_once",
                violation_error_code="product_tag.taken",
                violation_error_message="This product already carries this tag.",
            ),
        ]
        indexes = [
            # Which products carry a tag: the search finds a tag by its words, then the products through this (CAT-3).
            models.Index(fields=["shop", "tag"], name="catalog_producttag_tag"),
        ]

    def __str__(self) -> str:
        return f"{self.product_id} tagged {self.tag_id}"


class SellingUnitStatus(models.TextChoices):
    # Active ⇄ archived, as a product's (02 §6). An archived unit leaves the counter and keeps its history: its prices
    # name it, and a sale's line will. Archived with no reason, as a product taken off a side (Jack, CAT-1's review: B):
    # its edit history keeps who and when.
    ACTIVE = "active", "Active"
    ARCHIVED = "archived", "Archived"


class SellingUnit(Editable):
    # A way of selling a product (02 §6, CAT-2): "Mfuko 50 kg", "Kilo", "Chupa 100 ml". Editable, as Product is. Its
    # prices are dated rows of their own (Price, CAT-2). Its size (`factor`) and its product are kept as first written,
    # by triggers in its migration (FixedColumnTrigger, P1): a new size is a new unit, the old one archived. Never
    # deleted (rule 7).

    # T1: the product belongs to the row's shop; the services check it. PROTECT: nothing is deleted (rule 7).
    # db_index=False: the index in Meta leads with `shop`, then the product.
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    # The counter's label, the shop's own words: "Mfuko 50 kg". blank=True for clean()'s own code, as on a product's
    # name.
    name = models.CharField(max_length=40, blank=True)
    # The words the stock is written with, beside each count (UI-1's formatStock, STK-2): "mfuko 1", "mifuko 26". Two,
    # both typed by the shop, as no rule turns one into the other in Swahili; the same word twice where it doesn't
    # change ("chupa", "chupa"). The name can't serve: "Mfuko 50 kg 26" reads wrong. blank=True for clean()'s code.
    word_one = models.CharField(max_length=20, blank=True)
    word_many = models.CharField(max_length=20, blank=True)
    # Base units in one: 50 kg in a bag, 1 in a kilo, 0.1 L in a bottle of 100 ml (S2: a sale of 2 bags takes 100 kg out
    # of the stock). An exact decimal with 3 places, as every quantity is (ADR-0024). Above 0, kept as first written.
    factor = models.DecimalField(max_digits=14, decimal_places=3)
    # Sold by weight, so a count may have decimals: 2.5 kilo. A bag is counted whole.
    is_weighed = models.BooleanField(default=False)
    # The code printed on this size's packet. Kept now, read when scanning comes (Later); until then nothing checks that
    # two units don't share one, as for a product's barcodes.
    barcode = models.CharField(max_length=40, blank=True)
    # The counter's first pick for this product: one per product (the rule below), the first unit added; the services
    # move it when another is made the default (CAT-2).
    is_default = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=SellingUnitStatus, default=SellingUnitStatus.ACTIVE)

    class Meta(Editable.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=SellingUnitStatus.values),
                name="catalog_sellingunit_status_known",
                violation_error_code="selling_unit.status_unknown",
            ),
            models.CheckConstraint(
                condition=~models.Q(name=""),
                name="catalog_sellingunit_name_not_blank",
                violation_error_code="selling_unit.name_blank",
            ),
            models.CheckConstraint(
                condition=~models.Q(word_one=""),
                name="catalog_sellingunit_word_one_not_blank",
                violation_error_code="selling_unit.word_blank",
            ),
            models.CheckConstraint(
                condition=~models.Q(word_many=""),
                name="catalog_sellingunit_word_many_not_blank",
                violation_error_code="selling_unit.word_blank",
            ),
            # P1: a bag of 0 kg would take nothing out of the stock, and one below 0 would put kilos back.
            models.CheckConstraint(
                condition=models.Q(factor__gt=0, factor__lt=QUANTITY_TOP),
                name="catalog_sellingunit_factor_above_zero",
                violation_error_code="selling_unit.factor_invalid",
            ),
            # One active unit per name on a product, whatever the letter case: "Mfuko 50 kg" and "MFUKO 50 KG" would be
            # one choice to a seller, with two prices. An archived one frees the name, so a size typed wrong is added
            # again under its name. Over the name in small letters, an expression, so Django uses this rule's own code,
            # as on a product's name.
            models.UniqueConstraint(
                models.F("shop"),
                models.F("product"),
                Lower("name"),
                condition=models.Q(status=SellingUnitStatus.ACTIVE),
                name="catalog_sellingunit_name_unique",
                violation_error_code="selling_unit.name_taken",
                violation_error_message="Another unit of this product has this name.",
            ),
            # One default per product: two would leave the counter guessing which to show first. The services move it,
            # switching the old one off in the same action, so no person meets this rule. The message is there for the
            # code's sake, as on ProductSide's rule.
            models.UniqueConstraint(
                fields=["shop", "product"],
                condition=models.Q(is_default=True),
                name="catalog_sellingunit_one_default",
                violation_error_code="selling_unit.default_taken",
                violation_error_message="Another unit of this product is the default.",
            ),
            # The default is on the counter, so never archived: make another the default first.
            models.CheckConstraint(
                condition=models.Q(is_default=False) | models.Q(status=SellingUnitStatus.ACTIVE),
                name="catalog_sellingunit_default_active",
                violation_error_code="selling_unit.default_archived",
            ),
        ]
        indexes = [
            # A product's units, archived ones too: the services read them to add, archive and move the default, and
            # the laptops' copy (CAT-6) by product. Leads with `shop`, as every index does (03 §9).
            models.Index(fields=["shop", "product"], name="catalog_sellingunit_product"),
        ]

    def __str__(self) -> str:
        return self.name

    def clean_fields(self, exclude: Collection[str] | None = None) -> None:
        # The name, the words and the barcode, trimmed before the fields' own checks, so the spaces a person typed
        # around one never count against its length, as on a product's name (Product.clean_fields).
        self.name = (self.name or "").strip()
        self.word_one = (self.word_one or "").strip()
        self.word_many = (self.word_many or "").strip()
        self.barcode = (self.barcode or "").strip()
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        # Blanks (spaces alone are "" by now) and a size of 0 or less refused beside their boxes, each with its code;
        # filed under its field, the rule in Meta that reads it is then skipped, so it never speaks for the whole row
        # (`__all__`), which CAT-4's form would show with no box: one code, not two, as on a product's name.
        super().clean()
        errors: dict[str, ValidationError] = {}
        if not self.name:
            errors["name"] = ValidationError("A unit needs a name.", code="selling_unit.name_blank")
        for field in ("word_one", "word_many"):
            if not getattr(self, field):
                errors[field] = ValidationError("A unit needs its counting word.", code="selling_unit.word_blank")
        # P1. Only a size that is a number: one that isn't was refused by its field's own check, before this.
        if isinstance(self.factor, Decimal) and self.factor.is_finite() and self.factor <= 0:
            errors["factor"] = ValidationError("A unit's size is above 0.", code="selling_unit.factor_invalid")
        if errors:
            raise ValidationError(errors)

    def validate_constraints(self, exclude: Collection[str] | None = None) -> None:
        # The name's rule is over Lower("name"), an expression, so Django files its refusal for the whole row
        # (`__all__`). Moved under `name`, beside the box it is about, as Product.validate_constraints does: a kipimo's
        # Badilisha renamed as the bag is says it there (CAT-11), as + Ongeza kipimo and Bidhaa mpya do.
        try:
            super().validate_constraints(exclude=exclude)
        except ValidationError as refused:
            errors = refused.error_dict
            for error in errors.pop(NON_FIELD_ERRORS, []):
                taken = error.code == "selling_unit.name_taken"
                errors.setdefault("name" if taken else NON_FIELD_ERRORS, []).append(error)
            raise ValidationError(errors) from None


def whole_above_zero(amount: object) -> bool:
    # A price's amount as the shop's money is: whole shillings above 0 (Jack, 16 Nov 2026). Anything else, a number that
    # isn't one (NaN) included, is not, so a comparison never meets it.
    return isinstance(amount, Decimal) and amount.is_finite() and amount > 0 and amount == amount.to_integral_value()


class Price(AppendOnly):
    # One dated price of a selling unit (02 §6, CAT-2): "from 1 Dec, the bag is 65,000 retail, 62,000 jumla, floor
    # 60,000" (E2). A dated rule, so a ledger (rule 2), as a Setting is: a new price is a new row from its day, and the
    # old one stays, so the history says what the bag cost on any day. AppendOnly (CORE-3) refuses a second save() and
    # any delete() in Python, and the trigger in this table's migration refuses the same in PostgreSQL (ADR-0021). Of
    # two rows on one day, the one written last counts (price_on, apps/catalog/selectors.py): a typo made this morning
    # is fixed with one more row for today (03 §9). Who set it is the row's `created_by` (02 v1.7). Written only by
    # set_price (apps/catalog/services.py), which asks who may and refuses a day gone by. On the laptops too (CAT-6),
    # the ones to come included, so they switch on their day, offline (03 §5.8). A sale copies the price it used onto
    # its line (T4), so a new price never changes a sale made before it.

    # Whose price: a unit, as the bag and the kilo have prices of their own. PROTECT: nothing is deleted. No index of
    # its own: the lookup below leads with `shop`, then the unit.
    selling_unit = models.ForeignKey(SellingUnit, on_delete=models.PROTECT, related_name="+", db_index=False)
    # Money, so numeric(14,2) and a Decimal, never a float (rule 3, 03 §9); in whole shillings above 0, as clean() and
    # the rules below hold. Retail is what a customer pays; jumla, the wholesale price for a jumla customer or sale,
    # empty when the unit has none; floor, the lowest a seller may bargain down to alone (E2), empty when nobody may
    # bargain on it.
    retail = models.DecimalField(max_digits=14, decimal_places=2)
    jumla = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    floor = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    # The shop's day the price starts on: a business date, not a moment (02 §1). Today or a day to come; never a day
    # gone by, which set_price checks, as it knows the shop's today.
    effective_from = models.DateField()
    # Why the price changed, in the shop's own words ("Bei mpya ya msambazaji"); optional.
    note = models.CharField(max_length=200, blank=True)

    class Meta(AppendOnly.Meta):
        # Built on AppendOnly.Meta, so `objects`, with the shop guard, stays the default manager (CORE-2). Each rule
        # carries the code clean() files beside its box; the database holds the same for whatever writes past it. An
        # empty jumla or floor passes each rule that reads it, as PostgreSQL passes a rule it can't answer (NULL), and
        # Django's own check of a row does the same: empty is "none", never 0.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(retail__gt=0, retail__lt=MONEY_TOP, retail=Floor("retail")),
                name="catalog_price_retail_whole_above_zero",
                violation_error_code="price.retail_invalid",
            ),
            models.CheckConstraint(
                condition=models.Q(jumla__gt=0, jumla__lt=MONEY_TOP, jumla=Floor("jumla")),
                name="catalog_price_jumla_whole_above_zero",
                violation_error_code="price.jumla_invalid",
            ),
            models.CheckConstraint(
                condition=models.Q(floor__gt=0, floor__lt=MONEY_TOP, floor=Floor("floor")),
                name="catalog_price_floor_whole_above_zero",
                violation_error_code="price.floor_invalid",
            ),
            # P2, floor ≤ jumla ≤ retail (02 §16, a default): jumla dearer than retail, or a floor a seller would
            # bargain up to, is a typo. Three rules, one per pair, so each says which two disagree; floor against
            # retail matters when there is no jumla.
            models.CheckConstraint(
                condition=models.Q(jumla__lte=models.F("retail")),
                name="catalog_price_jumla_not_above_retail",
                violation_error_code="price.jumla_above_retail",
            ),
            models.CheckConstraint(
                condition=models.Q(floor__lte=models.F("jumla")),
                name="catalog_price_floor_not_above_jumla",
                violation_error_code="price.floor_above_jumla",
            ),
            models.CheckConstraint(
                condition=models.Q(floor__lte=models.F("retail")),
                name="catalog_price_floor_not_above_retail",
                violation_error_code="price.floor_above_retail",
            ),
        ]
        indexes = [
            # price_on's question: this unit's rows from a day back, newest day first; and a unit's history, newest
            # first (CAT-5). Leads with `shop`, as every index does (03 §9).
            models.Index(fields=["shop", "selling_unit", "effective_from"], name="catalog_price_lookup"),
        ]

    def __str__(self) -> str:
        return f"{self.retail} from {self.effective_from}"

    def clean(self) -> None:
        # full_clean runs this after each field's own checks and before the rules in Meta. Each mistake beside its own
        # box, with its code (ADR-0032); filed under its field, the rules in Meta that read that field are then
        # skipped, so a rule in Meta never speaks for the whole row (`__all__`), which a form shows with no box. So
        # each of the six rules in Meta has its twin here, asked of every pair whose two amounts are good.
        super().clean()
        errors: dict[str, ValidationError] = {}
        for field, code in (
            ("retail", "price.retail_invalid"),
            ("jumla", "price.jumla_invalid"),
            ("floor", "price.floor_invalid"),
        ):
            amount = getattr(self, field)
            # Retail is never empty (its field says so first, "null"); jumla and floor may be.
            if amount is not None and not whole_above_zero(amount):
                errors[field] = ValidationError("A price is a whole amount above 0.", code=code)
        # The amounts that are good: whole, above 0, and there. A bad one is already filed, and asks nothing more, as
        # the rules in Meta that read it are skipped too.
        retail, jumla, floor = (
            None if field in errors else getattr(self, field) for field in ("retail", "jumla", "floor")
        )
        # P2, one pair at a time, each pair on its own, so two mistakes are both said. Jumla against retail.
        if jumla is not None and retail is not None and jumla > retail:
            errors["jumla"] = ValidationError("Jumla can't be above retail.", code="price.jumla_above_retail")
        # The floor against jumla, then against retail: one code for the floor's box, the first it breaks. Against
        # retail even when there is a jumla, as a jumla above retail lets a floor between them through the first.
        if floor is not None and "floor" not in errors:
            if jumla is not None and floor > jumla:
                errors["floor"] = ValidationError("The floor can't be above jumla.", code="price.floor_above_jumla")
            elif retail is not None and floor > retail:
                errors["floor"] = ValidationError("The floor can't be above retail.", code="price.floor_above_retail")
        if errors:
            raise ValidationError(errors)


class CostSource(models.TextChoices):
    # Where a buying price came from (02 §6): a delivery completed with its prices (STK-3), the opening stock count,
    # typed by hand (set_cost, CAT-2), or the product sheet's import (DATA-4). Each card adds the service that writes
    # its own.
    DELIVERY = "delivery", "Delivery"
    OPENING_COUNT = "opening_count", "Opening count"
    MANUAL = "manual", "Manual"
    IMPORT = "import", "Import"


class ProductCost(AppendOnly):
    # One dated buying price of a product, per base unit (02 §6, CAT-2): "from 1 Dec, pumba costs the shop 1,100 a kg".
    # Profit is worked out from the latest (ADR-0011): a sale's posting copies it onto its line (SALE-2), so a new one
    # never changes a sale made before it (T4). No row is "unknown", never a guess. A dated rule, so a ledger (rule 2),
    # as a Price is: never changed or deleted (the trigger in its migration), the row written last counting on its day.
    # Seen only with cost.view (buying_price, apps/catalog/selectors.py), and never in the change log, so no laptop ever
    # holds one (02 §17): set_cost writes no line, and the table has no type code to write one with.

    # Whose buying price: the product's, one for every side and every selling unit, as it is per base unit (a bag's is
    # 50 times a kg's). PROTECT: nothing is deleted. No index of its own: the lookup below leads with `shop`.
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+", db_index=False)
    # Money, numeric(14,2) and a Decimal (rule 3), in whole shillings above 0, as the shop's money has no cents (Jack,
    # 16 Nov 2026): a delivery's cost per bag, divided by its kilos, is rounded before it is kept (STK-3).
    cost = models.DecimalField(max_digits=14, decimal_places=2)
    # The shop's day it starts on (02 §1); today or a day to come, as a price's.
    effective_from = models.DateField()
    source = models.CharField(max_length=20, choices=CostSource)

    class Meta(AppendOnly.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cost__gt=0, cost__lt=MONEY_TOP, cost=Floor("cost")),
                name="catalog_productcost_whole_above_zero",
                violation_error_code="product_cost.amount_invalid",
            ),
            # Only the four: a fifth would say nothing of where the price came from.
            models.CheckConstraint(
                condition=models.Q(source__in=CostSource.values),
                name="catalog_productcost_source_known",
                violation_error_code="product_cost.source_unknown",
            ),
        ]
        indexes = [
            # buying_price's question: this product's rows from a day back, newest day first. Leads with `shop`.
            models.Index(fields=["shop", "product", "effective_from"], name="catalog_productcost_lookup"),
        ]

    def __str__(self) -> str:
        return f"{self.cost} from {self.effective_from}"

    def clean(self) -> None:
        # Beside its box, with its code, so the rule in Meta is skipped: one code, not two, as on a price's amounts.
        super().clean()
        if self.cost is not None and not whole_above_zero(self.cost):
            raise ValidationError(
                {
                    "cost": ValidationError(
                        "A buying price is a whole amount above 0.", code="product_cost.amount_invalid"
                    )
                }
            )
