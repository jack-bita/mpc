"""apps/demo/products.py — what the demo shop sells (CAT-3): its tags, its products, their selling units and today's
prices, so a visitor's Bidhaa has boxes to show and a search to try.

Two dozen made-up products an agro-vet and farm-supply shop sells, on its two sides: Dawa's dips, pour-ons, dewormers,
vaccines and an injection a vet must prescribe; Vyakula's bran, mashes and bone meal, sold by the bag and by the kilo;
and a mineral lick both sell. Tagged as a shop would tag them, so the search finds them by what customers say: "kupe"
brings the three tick medicines, and only them, through the tag Kupe, which no other product carries and no other
word holds; "bran" brings the pumba; "pmba" brings the pumba alone, as close, as no other word starts with "p" and ends
in "ba" (test_seed_demo_stocks_both_sides). Two have nothing to sell by yet: molasses with no unit, a dog's soap with
no price, as a shop's list has, so a visitor sees *Bado haina bei*.

Five of them show a photo (CAT-8), so a visitor's Bidhaa shows the feature: Pumba ya mahindi, Layers mash, Chumvi ya
madini, Ivermectin and Amitraz. Each a drawing, made up, with no words and no brand, kept as SVG beside its JPEG in
apps/demo/photos/ (made by frontend/scripts/draw-demo-photos.mjs), set by the system as each morning's demo is made
(picture_the_products).
The others have none, as most of a shop's products would at first.

Generic names and made-up prices only (rule 10): no real brand, no real shop's price. Pumba's bag is E2's (02 §18),
65,000 retail, 62,000 jumla, 60,000 floor; the rest only retail, which is what Bidhaa shows.

Written by the system (by=None) through the catalog's services, as a shop's first products would be (CAT-1, CAT-2),
inside the seed's one block for the shop (apps/demo/services.py), so their lines in the change log are numbered with
the shop's, for the laptops' copy (CAT-6). Prices start today: a price never starts on a day gone by (CAT-2). This
module owns the list and the one function that writes it; the seed's check that a morning's demo holds it reads the
same list (holds_its_products).
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from apps.catalog.models import Product, Tag, TagGroup
from apps.catalog.services import (
    StartingSide,
    add_product,
    add_selling_unit,
    add_tag,
    set_price,
    set_product_photo,
)
from apps.core.tenancy import shop_context
from apps.shops.models import Shop, Side


@dataclass(frozen=True)
class DemoTag:
    group: str
    name: str
    synonyms: tuple[str, ...] = ()


@dataclass(frozen=True)
class DemoUnit:
    # A way of selling it: its label, the words its stock is written with, its size in the product's base unit, and
    # its retail price from today (None: no price yet). The first is the product's default (CAT-2).
    name: str
    word_one: str
    word_many: str
    factor: str
    retail: str | None
    is_weighed: bool = False
    jumla: str | None = None
    floor: str | None = None


@dataclass(frozen=True)
class DemoProduct:
    name: str
    # The sides it is sold on, by their letters (SIDES, apps/demo/services.py): D Dawa, F Vyakula.
    sides: tuple[str, ...]
    base_unit: str
    other_names: tuple[str, ...] = ()
    # Its tags, by name, from DEMO_TAGS.
    tags: tuple[str, ...] = ()
    units: tuple[DemoUnit, ...] = ()
    tracks_batches: bool = False
    prescription_only: bool = False
    # Its drawn photo, a JPEG's name in PHOTOS (CAT-8); None: no photo, as most have none.
    photo: str | None = None


# The drawn photos the seed sets, each beside the SVG it was made from (CAT-8).
PHOTOS = Path(__file__).parent / "photos"

KUPE = "Kupe"
MINYOO = "Minyoo"
CHANJO = "Chanjo"
ANTIBIOTIKI = "Antibiotiki"
NGOMBE = "Ng'ombe"
KUKU = "Kuku"
MBUZI = "Mbuzi"
MADINI = "Madini"

DEMO_TAGS = (
    DemoTag(TagGroup.USE, KUPE, ("dawa ya kupe", "tick", "ticks")),
    DemoTag(TagGroup.USE, MINYOO, ("dawa ya minyoo", "worms", "dewormer")),
    DemoTag(TagGroup.USE, CHANJO, ("vaccine",)),
    DemoTag(TagGroup.USE, ANTIBIOTIKI, ("antibiotic",)),
    DemoTag(TagGroup.ANIMAL, NGOMBE, ("cattle", "cow")),
    DemoTag(TagGroup.ANIMAL, KUKU, ("chicken", "poultry")),
    DemoTag(TagGroup.ANIMAL, MBUZI, ("goat",)),
    DemoTag(TagGroup.TYPE, MADINI, ("mineral",)),
)


def _bottle(size: str, factor: str, retail: str | None) -> DemoUnit:
    return DemoUnit(f"Chupa {size}", "chupa", "chupa", factor, retail)


def _bag(kilos: str, retail: str, *, jumla: str | None = None, floor: str | None = None) -> DemoUnit:
    return DemoUnit(f"Mfuko {kilos} kg", "mfuko", "mifuko", kilos, retail, jumla=jumla, floor=floor)


def _kilo(retail: str) -> DemoUnit:
    return DemoUnit("Kilo", "kilo", "kilo", "1", retail, is_weighed=True)


def _piece(retail: str | None, name: str = "Kipande", factor: str = "1") -> DemoUnit:
    return DemoUnit(name, "kipande", "vipande", factor, retail)


DEMO_PRODUCTS = (
    # Dawa: the three tick medicines, tagged Kupe.
    DemoProduct(
        "Amitraz 12.5% 100 ml",
        ("D",),
        "L",
        ("dawa ya kuogesha",),
        (KUPE, NGOMBE),
        (_bottle("100 ml", "0.1", "8000"),),
        photo="amitraz.jpg",
    ),
    DemoProduct(
        "Cypermethrin pour-on 500 ml",
        ("D",),
        "L",
        ("dawa ya kumwagia mgongoni",),
        (KUPE, NGOMBE),
        (_bottle("500 ml", "0.5", "15000"),),
    ),
    DemoProduct(
        "Ivermectin 1% 50 ml",
        ("D",),
        "L",
        ("sindano ya minyoo",),
        (KUPE, MINYOO, NGOMBE),
        (_bottle("50 ml", "0.05", "12000"),),
        photo="ivermectin.jpg",
        tracks_batches=True,
        prescription_only=True,
    ),
    # Dawa: dewormers, an antibiotic, vaccines, and what goes with them.
    DemoProduct(
        "Albendazole 2.5% 1 L",
        ("D",),
        "L",
        ("dawa ya minyoo ya kunywesha",),
        (MINYOO, MBUZI, NGOMBE),
        (_bottle("1 L", "1", "18000"),),
        tracks_batches=True,
    ),
    DemoProduct(
        "Levamisole vidonge",
        ("D",),
        "pcs",
        ("levamisole tablets",),
        (MINYOO, KUKU),
        (DemoUnit("Pakiti ya 10", "pakiti", "pakiti", "10", "4500"), _piece("500", name="Kidonge")),
    ),
    DemoProduct(
        "Oxytetracycline 20% 100 ml",
        ("D",),
        "L",
        ("oxy",),
        (ANTIBIOTIKI, NGOMBE),
        (_bottle("100 ml", "0.1", "9500"),),
        tracks_batches=True,
        prescription_only=True,
    ),
    DemoProduct(
        "Chanjo ya kideri, dozi 100",
        ("D",),
        "pcs",
        ("newcastle vaccine",),
        (CHANJO, KUKU),
        (_bottle("ya dozi 100", "1", "6000"),),
        tracks_batches=True,
    ),
    DemoProduct(
        "Chanjo ya gumboro, dozi 100",
        ("D",),
        "pcs",
        ("gumboro vaccine",),
        (CHANJO, KUKU),
        (_bottle("ya dozi 100", "1", "6500"),),
        tracks_batches=True,
    ),
    DemoProduct(
        "Vitamini ya kuku 100 g",
        ("D",),
        "kg",
        ("multivitamin",),
        (KUKU,),
        (DemoUnit("Pakiti 100 g", "pakiti", "pakiti", "0.1", "3000"),),
    ),
    DemoProduct("Sindano 10 ml", ("D",), "pcs", ("syringe",), (), (_piece("1000"),)),
    # A sprayer, not a "bomba": a word ending in "mba" would come close to "pmba" too.
    DemoProduct("Pampu ya kunyunyizia 16 L", ("D",), "pcs", ("sprayer",), (), (_piece("45000"),)),
    # A soap with its unit but no price yet: Bado haina bei.
    DemoProduct("Sabuni ya mbwa", ("D",), "pcs", ("dog shampoo",), (), (_piece(None),)),
    # Both sides sell the mineral lick (CAT-1's example of a product on two sides).
    DemoProduct(
        "Chumvi ya madini",
        ("D", "F"),
        "kg",
        ("jiwe la chumvi", "mineral lick"),
        (MADINI, NGOMBE, MBUZI),
        (_piece("5000", name="Kipande 2 kg", factor="2"),),
        photo="chumvi.jpg",
    ),
    # Vyakula: bran and meals, by the bag and by the kilo.
    DemoProduct(
        "Pumba ya mahindi",
        ("F",),
        "kg",
        ("pumba", "bran"),
        (NGOMBE,),
        (_bag("50", "65000", jumla="62000", floor="60000"), _kilo("1400")),
        photo="pumba.jpg",
    ),
    DemoProduct(
        "Layers mash",
        ("F",),
        "kg",
        ("chakula cha kuku wa mayai",),
        (KUKU,),
        (_bag("70", "98000"), _kilo("1450")),
        photo="layers-mash.jpg",
    ),
    DemoProduct("Broiler starter", ("F",), "kg", ("chakula cha vifaranga",), (KUKU,), (_bag("50", "85000"),)),
    DemoProduct("Growers mash", ("F",), "kg", ("chakula cha kuku wanaokua",), (KUKU,), (_bag("70", "90000"),)),
    DemoProduct("Dairy meal", ("F",), "kg", ("chakula cha ng'ombe wa maziwa",), (NGOMBE,), (_bag("70", "75000"),)),
    DemoProduct(
        "Mashudu ya alizeti", ("F",), "kg", ("sunflower cake",), (NGOMBE,), (_bag("50", "45000"), _kilo("1000"))
    ),
    DemoProduct("Unga wa mifupa", ("F",), "kg", ("bone meal",), (MADINI,), (_kilo("2000"),)),
    DemoProduct("Dagaa wa kuku", ("F",), "kg", ("fish meal",), (KUKU,), (_kilo("3500"),)),
    DemoProduct("Chokaa ya mifugo", ("F",), "kg", ("limestone",), (MADINI,), (_bag("50", "25000"),)),
    # Molasses with no unit yet: nothing to sell it by, so no price either.
    DemoProduct("Molasses", ("F",), "L", ("sukari guru",)),
)


def stock_the_shop(shop: Shop, sides: Mapping[str, Side], today: date) -> None:
    """Write DEMO_TAGS and DEMO_PRODUCTS into the demo `shop`, as the system, each product on its `sides` (by letter),
    with its units and their prices from `today`. Called inside the seed's block for the shop, which every service here
    joins (recording_changes), with the shop open. Their photos come after that block (picture_the_products)."""
    tags: dict[str, Tag] = {}
    for tag in DEMO_TAGS:
        tags[tag.name] = add_tag(
            shop, tag_id=uuid.uuid7(), group=tag.group, name=tag.name, synonyms=tag.synonyms, by=None
        )
    for item in DEMO_PRODUCTS:
        product = add_product(
            shop,
            product_id=uuid.uuid7(),
            name=item.name,
            base_unit=item.base_unit,
            sides=[StartingSide(sides[code]) for code in item.sides],
            tags=[tags[name] for name in item.tags],
            other_names=item.other_names,
            tracks_batches=item.tracks_batches,
            prescription_only=item.prescription_only,
            by=None,
        )
        for sold_as in item.units:
            unit = add_selling_unit(
                product,
                unit_id=uuid.uuid7(),
                name=sold_as.name,
                word_one=sold_as.word_one,
                word_many=sold_as.word_many,
                factor=Decimal(sold_as.factor),
                is_weighed=sold_as.is_weighed,
                by=None,
            )
            if sold_as.retail is not None:
                set_price(
                    unit,
                    price_id=uuid.uuid7(),
                    retail=Decimal(sold_as.retail),
                    jumla=None if sold_as.jumla is None else Decimal(sold_as.jumla),
                    floor=None if sold_as.floor is None else Decimal(sold_as.floor),
                    effective_from=today,
                    by=None,
                )


def picture_the_products(shop: Shop) -> None:
    """Set each DEMO_PRODUCTS' drawn photo, as the system (CAT-8), on the products stock_the_shop made in the open
    `shop`. After the shop's block, as the taps are: a photo is set in a transaction of its own, whose block numbers its
    line at its own end (apps/core/changes.py), so it can't join the shop's block; the shop's lines are numbered first,
    all at once (SYNC-15), then each photo's."""
    for item in DEMO_PRODUCTS:
        if item.photo is None:
            continue
        with shop_context(shop):
            product = Product.objects.get(name=item.name, created_by__isnull=True)
        # As the system (by=None): the one way a photo is kept on the demo, where every visitor's is refused
        # (demo.product_photos_fixed). Its first, so it replaces none. Kept in the demo's database with its row
        # (DatabaseStorage), so a restart of the free plan loses none, and each morning's wipe takes yesterday's.
        set_product_photo(
            product,
            photo_id=uuid.uuid7(),
            instead_of=None,
            content=(PHOTOS / item.photo).read_bytes(),
            by=None,
        )


def holds_its_products(shop: Shop) -> bool:
    """Whether today's demo holds every product this list makes, as the system made them: as for its rules, a deploy
    whose seed sells a new product must not keep a demo an older seed made that morning without it, or Bidhaa would
    lack it until the next morning. Known by its name among the products the system made: no visitor can add or
    rename one yet (CAT-4 decides what a visitor's change does). And each with its drawn photo (CAT-8): a demo made
    that morning before the seed brought photos would show none until the next; no visitor can set or take one off
    there (demo.product_photos_fixed)."""
    with shop_context(shop):
        made = set(Product.objects.filter(created_by__isnull=True).values_list("name", flat=True))
        pictured = set(
            Product.objects.filter(created_by__isnull=True, photo__isnull=False).values_list("name", flat=True)
        )
    return {item.name for item in DEMO_PRODUCTS} <= made and {
        item.name for item in DEMO_PRODUCTS if item.photo is not None
    } <= pictured
