"""apps/catalog/services.py — every write to the catalog's tables, one function per action (03 §5).

write_units puts the four units back (CAT-1). The migration writes them once on every new database; the demo seed's
wipe empties every table each morning, units too, so the seed calls this after it (DATA-1).

The product's actions (CAT-1): add_product, change_product, archive_product and bring_back_product; a side's own row,
put_on_side and change_product_side; and the shop's tags, add_tag and change_tag. Its selling units (CAT-2):
add_selling_unit, change_selling_unit and make_default_unit; their dated prices, set_price; and the product's dated
buying prices, set_cost. And Bidhaa mpya's one Hifadhi (CAT-4), add_product_with_units: a product with each kipimo and
its price, saved together or not at all; and + Ongeza kipimo's (CAT-11), add_unit_with_price: one more kipimo with its
price from today, the same way. Badilisha bei's (CAT-5), change_prices: new prices for several vipimo from one
day, the same way. A product's photo (CAT-8): set_product_photo and remove_product_photo. Who may is one
rule, 02 §6 (Jack, CAT-1: B), in apps/catalog/permissions.py:
`product.manage` on the product's sides, never on the whole shop; `price.change` for a price; both `cost.view` and
`price.change` for a buying price.

    the action                                       the key on
    add a product, with its tags                     every side it starts on
    add it with its vipimo and prices (Bidhaa mpya)  every side it starts on, price.change too
    change it or its tags, archive it, bring back    every side it is sold on
    set or take off its photo                        every side it is sold on, as Badilisha (CAT-8)
    add, change or archive a selling unit            every side it is sold on: the bag is sold on each of them
    add one with its price (Ongeza kipimo)           every side it is sold on, price.change too
    set a price (price.change)                       every side it is sold on: one price for every side (spec §6)
    change several vipimo's prices (Badilisha bei)   every side it is sold on, as a price (CAT-5)
    type a buying price (cost.view and price.change) every side it is sold on: seeing it and setting prices both
    put it on a new side                             the new side
    change one side's row (shelf, reorder, sold?)    that side
    add a tag (Kupe)                                 a side at least: a new word changes no product
    change a tag (its name, its synonyms)            every side of the shop: every product carrying it is found anew

A change to the product itself reaches every side it is sold on, so the Order writer on Vyakula alone may change a
Vyakula product, and not the mineral lick both sides sell. `by=None` is the system or the superuser, as the demo seed
sets a shop up: nobody's key is asked. Every action saves inside recording_changes and names each row, so the laptops'
copy (CAT-6) gets every change from the first one: every action but set_cost, on purpose. A buying price must never
reach a laptop (02 §17), so it writes no line in the change log at all, in a plain transaction; never "fix" it to match.

Locks: each action on a product, or on one of its sides' rows or its units, locks the product's row first (FOR NO KEY
UPDATE, as editing() does), and only then reads its sides. So the sides a change was checked on are the sides it lands
on: a side put on, or taken off, while someone renames the product waits for the rename, or the rename waits for it.
Always the product's row first, then a side's row or a unit's, never the other way round, so two actions never wait for
each other. Every action on a unit holds its product's lock, so a product's units are read under it as they are.
"""

import datetime as dt
import uuid
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass
from decimal import Decimal

import psycopg
from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import (
    CostSource,
    Price,
    Product,
    ProductCost,
    ProductSide,
    ProductStatus,
    ProductTag,
    SellingUnit,
    SellingUnitStatus,
    Tag,
    Unit,
    UnitCode,
)
from apps.catalog.permissions import (
    require_on_a_side_at_least,
    require_on_every_side,
    require_on_every_side_of_the_shop,
    require_on_sides,
)
from apps.catalog.selectors import base_unit_fixed, batches_fixed
from apps.control.models import Attachment, AttachmentKind, AuditAction
from apps.control.services import adding_attachment, audit, receive_attachment_file, remove_attachment_file
from apps.core.acting import acting_as
from apps.core.changes import record_change, recording_changes
from apps.core.editing import VersionConflict, editing
from apps.core.models import ChangeOp
from apps.core.permissions import Permission
from apps.core.tenancy import ALL_SHOPS, ShopMismatch, current_shop
from apps.people.models import StaffMember
from apps.people.permissions import require
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today


def write_units() -> None:
    """Make sure the four units are there: the missing ones are written, the ones there are left as they are. One
    INSERT … ON CONFLICT DO NOTHING (`ignore_conflicts`), so running it twice changes nothing, and nothing is read
    first that another start could change in between.

    A test marked `django_db(transaction=True)` runs after tests that empty every table, units included (pytest-django
    runs those last, and Django empties the tables after each one): one that needs a unit calls this first. So does a
    run with `pytest --reuse-db`, whose kept database may have been left with no units by such a test."""
    Unit.objects.bulk_create([Unit(code=code) for code in UnitCode.values], ignore_conflicts=True)


@dataclass(frozen=True)
class StartingSide:
    """A side a new product starts on, with what is that side's own: its shelf label, and when to buy more (in the
    product's base unit; None: no reminder)."""

    side: Side
    shelf_label: str = ""
    reorder_level: Decimal | None = None
    reorder_qty: Decimal | None = None


def add_product(
    shop: Shop,
    *,
    product_id: uuid.UUID,
    name: str,
    base_unit: str,
    sides: Sequence[StartingSide],
    by: StaffMember | None,
    tags: Sequence[Tag] = (),
    other_names: Sequence[str] = (),
    barcodes: Sequence[str] = (),
    tracks_batches: bool = False,
    prescription_only: bool = False,
) -> Product:
    """Add a product to the shop's list, on the sides it starts on (02 §6): Pumba, in kg, on Vyakula. `product_id`: the
    client's (ADR-0007), so a form sent twice makes one product (CreateOnceMixin, CAT-4). `base_unit`: the unit's code,
    "kg". `tags`: the tags it carries, each once. `by`: who adds it, with product.manage on every side it starts on;
    None for the system or the superuser. Refuses no side at all (product.side_required); and what the tables refuse,
    each beside its box: no name (product.name_blank), a name an active product has (product.name_taken), a unit not of
    the four, a side twice (product_side.taken), a reorder level below 0 or an amount of 0. Returns the product as
    saved."""
    # T1: a person or a side of another shop is a bug in the calling code, never a person's mistake: the route finds
    # them in the one shop open. A server error, before anything is read.
    if by is not None and by.shop_id != shop.pk:
        raise ShopMismatch("add_product was given a person of another shop.")
    if any(start.side.shop_id != shop.pk for start in sides):
        raise ShopMismatch("add_product was given a side of another shop.")
    _check_tags_of(shop.pk, tags)
    # A product on no side is sold nowhere, and "every side it is sold on" would ask nobody's key: refused, beside the
    # sides' boxes.
    if not sides:
        raise ValidationError(
            {"sides": ValidationError("A product starts on one side at least.", code="product.side_required")}
        )
    with recording_changes(shop):
        # First, so someone without the key on one of the sides writes nothing; read afresh, so a key taken away a
        # moment ago counts.
        require_on_sides(by, [start.side for start in sides], keys=(Permission.PRODUCT_MANAGE,))
        product = Product(
            id=product_id,
            shop=shop,
            name=name,
            other_names=list(other_names),
            base_unit_id=base_unit,
            barcodes=list(barcodes),
            tracks_batches=tracks_batches,
            prescription_only=prescription_only,
            created_by=by,
        )
        # The table's checks first, so a person gets a code beside the box, not a database error (ADR-0032); it trims
        # the name and tidies the lists.
        product.full_clean()
        _insert_product(product)
        # After the insert's own part, at the block's own level (apps/core/changes.py).
        record_change(product)
        for start in sides:
            row = ProductSide(
                shop=shop,
                product=product,
                side=start.side,
                shelf_label=start.shelf_label,
                reorder_level=start.reorder_level,
                reorder_qty=start.reorder_qty,
                created_by=by,
            )
            # A side named twice meets the first's row here (product_side.taken), and the whole product goes back.
            row.full_clean()
            row.save(force_insert=True)
            record_change(row)
        # Its tags reach every side it starts on, where the key was asked above.
        _set_tags(product, tags, by)
    return product


@dataclass(frozen=True)
class NewUnit:
    """One kipimo a new product comes with (CAT-4), or one added to it later (CAT-11), and its price from the shop's
    today: Pumba's "Mfuko 50 kg", counted "mfuko 1", "mifuko 26", 50 kg in one, at 65,000 retail, 62,000 jumla and a
    floor of 60,000 (E2). `unit_id` and `price_id`: the client's (ADR-0007), as for every row a person makes. `jumla`
    None: no jumla price; `floor` None: no bargaining."""

    unit_id: uuid.UUID
    price_id: uuid.UUID
    name: str
    word_one: str
    word_many: str
    factor: Decimal
    retail: Decimal
    is_weighed: bool = False
    jumla: Decimal | None = None
    floor: Decimal | None = None


def add_product_with_units(
    shop: Shop,
    *,
    product_id: uuid.UUID,
    name: str,
    base_unit: str,
    sides: Sequence[StartingSide],
    units: Sequence[NewUnit],
    by: StaffMember | None,
    tags: Sequence[Tag] = (),
    other_names: Sequence[str] = (),
    tracks_batches: bool = False,
    prescription_only: bool = False,
) -> Product:
    """Bidhaa mpya's one Hifadhi (CAT-4): a product with its sides and its tags (add_product), and each kipimo
    (add_selling_unit) with its price from the shop's today (set_price), all saved, or none. A Pumba saved without its
    price would reach the counters with nothing to sell it by. The first kipimo is the default, the counter's first
    pick (CAT-2). `by`: who adds it, with product.manage and price.change on every side it starts on, as the form types
    prices too; None for the system or the superuser. Refuses no kipimo at all (product.unit_required), what
    add_product refuses, and then every kipimo's mistakes together, each under its place in the list, counted from 0,
    as the route names a list's fields (`units.1.factor`). Returns the product as saved."""
    with recording_changes(shop):
        # Who may first, both keys at once, so someone without price.change learns nothing and has saved nothing when
        # refused: not a product with no price. Each service below asks its own key again, as it would called alone; a
        # few more reads of the person's keys, for a form saved once.
        require_on_sides(by, [start.side for start in sides], keys=(Permission.PRODUCT_MANAGE, Permission.PRICE_CHANGE))
        if not units:
            # No kipimo, no way of selling it: a counter would find it and never sell it.
            raise ValidationError(
                {"units": ValidationError("A product comes with one kipimo at least.", code="product.unit_required")}
            )
        # The product's own mistakes come first, beside its boxes: a kipimo needs its product saved.
        product = add_product(
            shop,
            product_id=product_id,
            name=name,
            base_unit=base_unit,
            sides=sides,
            by=by,
            tags=tags,
            other_names=other_names,
            tracks_batches=tracks_batches,
            prescription_only=prescription_only,
        )
        today = shop_today(shop)
        errors: dict[str, list[ValidationError]] = {}
        for place, new in enumerate(units):
            # Each service opens its block inside this one, as its own savepoint (apps/core/changes.py): a kipimo
            # refused goes back alone, and the next is still tried, so every kipimo's mistakes are said at once.
            with _filed_under(errors, f"units.{place}.", own_id="id"):
                unit = add_selling_unit(
                    product,
                    unit_id=new.unit_id,
                    name=new.name,
                    word_one=new.word_one,
                    word_many=new.word_many,
                    factor=new.factor,
                    is_weighed=new.is_weighed,
                    by=by,
                )
            # A kipimo refused before its price is tried says only its own mistakes; its price's come once those are
            # mended.
            if any(field.startswith(f"units.{place}.") for field in errors):
                continue
            # The price's own id is the form's price_id: its clash is said there, not beside the kipimo's.
            with _filed_under(errors, f"units.{place}.", own_id="price_id"):
                set_price(
                    unit,
                    price_id=new.price_id,
                    retail=new.retail,
                    jumla=new.jumla,
                    floor=new.floor,
                    effective_from=today,
                    by=by,
                )
        if errors:
            # Raised inside the block, so all of it goes back: the product, its sides, its tags and every kipimo saved.
            raise ValidationError(errors)
    return product


def add_unit_with_price(product: Product, new: NewUnit, *, by: StaffMember | None) -> SellingUnit:
    """+ Ongeza kipimo's one Hifadhi (CAT-11): one more kipimo for a product already sold (add_selling_unit), with its
    price from the shop's today (set_price), both saved, or neither: a kilo saved without its price would reach the
    counters with nothing to sell it by. Pumba sold by the bag gets "Kilo" at 700, weighed. It comes after the product's
    first kipimo, so the counter's first pick stays until someone moves it (make_default_unit). `by`: who adds it, with
    product.manage and price.change on every side the product is sold on, as the kilo and its price are sold on each;
    None for the system or the superuser. Refuses what add_selling_unit refuses, each beside its box, and then, once the
    kipimo is right, what set_price refuses, beside its own; an id another row holds is said beside `id` or `price_id`.
    Returns the unit as saved."""
    _check_person_of(product.shop_id, by, "add_unit_with_price")
    with recording_changes(product.shop_id):
        # The product's row first, as every action here: the sides both keys are asked on stay its sides until the
        # commit. Both keys at once, so someone without price.change learns nothing and has saved nothing when refused.
        # Each service below asks its own key again, as it would called alone.
        fresh = _lock(product.pk)
        require_on_every_side(by, fresh, keys=(Permission.PRODUCT_MANAGE, Permission.PRICE_CHANGE))
        # The product's own refusals here, before a kipimo is tried: inside _filed_under, a refusal of no box would be
        # filed beside the kipimo's name, and the demo's or a stopped product's words would read as the name's fault.
        _check_seed_product_fixed_on_demo(fresh, by)
        _check_active(fresh)
        errors: dict[str, list[ValidationError]] = {}
        # Each service opens its block inside this one, as its own savepoint (apps/core/changes.py), so a refusal is
        # filed beside its box, by the same rules as Bidhaa mpya's form (CAT-4), and travels up from here whole.
        with _filed_under(errors, "", own_id="id"):
            unit = add_selling_unit(
                fresh,
                unit_id=new.unit_id,
                name=new.name,
                word_one=new.word_one,
                word_many=new.word_many,
                factor=new.factor,
                is_weighed=new.is_weighed,
                by=by,
            )
        if errors:
            # The kipimo's own mistakes alone: its price can't be tried without it saved.
            raise ValidationError(errors)
        with _filed_under(errors, "", own_id="price_id"):
            set_price(
                unit,
                price_id=new.price_id,
                retail=new.retail,
                jumla=new.jumla,
                floor=new.floor,
                effective_from=shop_today(fresh.shop),
                by=by,
            )
        if errors:
            # Raised inside the block, so the kipimo goes back too: never a kilo with no price.
            raise ValidationError(errors)
    return unit


@dataclass(frozen=True)
class NewPrice:
    """One kipimo's row in Badilisha bei (CAT-5): its new prices from the Sheet's one day, the bag at 68,000 retail,
    65,000 jumla and a floor of 63,000. `unit_id`: which kipimo; `price_id`: the client's (ADR-0007). `jumla` None: no
    jumla price; `floor` None: no bargaining."""

    unit_id: uuid.UUID
    price_id: uuid.UUID
    retail: Decimal
    jumla: Decimal | None = None
    floor: Decimal | None = None


def change_prices(
    product: Product,
    *,
    effective_from: dt.date,
    prices: Sequence[NewPrice],
    by: StaffMember | None,
    note: str = "",
) -> list[Price]:
    """Badilisha bei's one Hifadhi (CAT-5): new prices for a product's vipimo, all from one day, all saved, or none.
    The supplier raises pumba: the bag at 68,000 and the kilo at 1,450 from Monday, so the bag and the kilo never
    disagree on any day. One set_price per kipimo, each with the Sheet's day and note. `by`: who sets them, with
    price.change on every side the product is sold on, as one price serves every side (spec §6); None for the system or
    the superuser. Refuses a stopped product (product.archived) and an empty list (price.none_sent); then, all
    together: the Sheet's day and note, once each, beside their boxes (price.date_past, and on the demo
    demo.prices_from_tomorrow and demo.no_note), and each kipimo's own mistakes under its place in the list, counted
    from 0 (`prices.1.floor`): a kipimo not of this product (price.unit_unknown) or named twice (price.unit_twice), a
    stopped one (selling_unit.archived, the kipimo's as a whole), its amounts (P2), an id taken (`prices.1.price_id`).
    Returns the prices as saved, in the order sent."""
    _check_person_of(product.shop_id, by, "change_prices")
    with recording_changes(product.shop_id):
        # The product's row first, as every action here, so the sides the key is asked on stay its sides until the
        # commit; set_price locks it again, inside this same transaction, which waits for nothing. Who may first, so
        # someone without the key learns nothing, not even that a kipimo is stopped.
        fresh = _lock(product.pk)
        require_on_every_side(by, fresh, keys=(Permission.PRICE_CHANGE,))
        _check_active(fresh)
        if not prices:
            # The Sheet sends nothing when nothing changed: an empty list is a bug in the calling code, said plainly.
            raise ValidationError({"prices": ValidationError("Send one price at least.", code="price.none_sent")})
        # This product's vipimo, read under its lock: a kipimo of another product would get a price the person never
        # saw on this page. Stopped ones too, so set_price says selling_unit.archived for one, not "unknown".
        units = {unit.pk: unit for unit in SellingUnit.objects.filter(product_id=fresh.pk)}
        errors: dict[str, list[ValidationError]] = {}
        # The Sheet's day and note first, once: each set_price below asks them again, and finds what is already said
        # here (setdefault), but a send whose every kipimo is refused before set_price would say none of them.
        _check_price_day_and_note(fresh, by, effective_from=effective_from, note=note, errors=errors)
        saved: list[Price] = []
        seen: set[uuid.UUID] = set()
        for place, new in enumerate(prices):
            unit = units.get(new.unit_id)
            if unit is None:
                errors[f"prices.{place}.unit"] = [
                    ValidationError("This kipimo is not this product's.", code="price.unit_unknown")
                ]
                continue
            if new.unit_id in seen:
                # Two rows for one kipimo on one day: which counts would hang on which was written last, a guess.
                errors[f"prices.{place}.unit"] = [
                    ValidationError("This kipimo is in the list twice.", code="price.unit_twice")
                ]
                continue
            seen.add(new.unit_id)
            # Each set_price opens its block inside this one, as its own savepoint (apps/core/changes.py): a kipimo
            # refused goes back alone, and the next is still tried, so every kipimo's mistakes are said at once.
            found: dict[str, list[ValidationError]] = {}
            with _filed_under(found, "", own_id="price_id"):
                saved.append(
                    set_price(
                        unit,
                        price_id=new.price_id,
                        retail=new.retail,
                        jumla=new.jumla,
                        floor=new.floor,
                        effective_from=effective_from,
                        note=note,
                        by=by,
                    )
                )
            for field, field_errors in found.items():
                if field in ("effective_from", "note"):
                    # The Sheet has one Kuanzia lini and one Sababu: each kipimo meets the same refusal of them, said
                    # once, beside the box, never once per kipimo.
                    errors.setdefault(field, field_errors)
                elif field == NON_FIELD_ERRORS:
                    # A refusal of no box (a stopped kipimo) is the kipimo's as a whole, as in Bidhaa mpya's list.
                    errors.setdefault(f"prices.{place}", []).extend(field_errors)
                else:
                    errors.setdefault(f"prices.{place}.{field}", []).extend(field_errors)
        if errors:
            # Raised inside the block, so every price saved above goes back too: never the bag's raise without the
            # kilo's.
            raise ValidationError(errors)
    return saved


@contextmanager
def _filed_under(errors: dict[str, list[ValidationError]], place: str, *, own_id: str) -> Iterator[None]:
    """Files what one service refuses for a kipimo under the box it names, behind `place`: in add_product_with_units
    the kipimo's place in the list, as the route names a list's fields (`units.1.factor`), so the next kipimo is still
    tried; in add_unit_with_price nothing, as the Sheet holds one kipimo (`factor`). `own_id`: the form's name for the
    saved row's own id, "id" for a kipimo, "price_id" for its price."""
    try:
        yield
    except ValidationError as refused:
        for field, field_errors in refused.update_error_dict({}).items():
            # The row's own id is the form's `own_id`: one this shop's row holds, which full_clean finds, said as the
            # id taken below. A name another kipimo of this product has comes beside `name` already
            # (SellingUnit.validate_constraints), so a refusal of no box stays one: the kipimo's as a whole in a list
            # (`units.1`), the whole request's in the Sheet, never a box it isn't about (CAT-11's review).
            if field == NON_FIELD_ERRORS:
                key = place.removesuffix(".") or NON_FIELD_ERRORS
            else:
                key = f"{place}{own_id if field == 'id' else field}"
            errors.setdefault(key, []).extend([ID_TAKEN] if field == "id" else field_errors)
    except IntegrityError as clash:
        # An id another shop's row holds, which only the insert finds, as the guard hides that row from full_clean:
        # said as the id taken, beside this kipimo's place, nothing more about whose it is (03 §5.4), never a server
        # error (CAT-4's review). The service's savepoint has rolled it back, so the next kipimo is still tried. Any
        # other clash is a bug, and goes up as it came.
        if not _broke_a_primary_key(clash):
            raise
        errors.setdefault(f"{place}{own_id}", []).append(ID_TAKEN)


# The client's id, taken by another row: the route's own code for it (apps/core/api/base.py, CreateOnceMixin).
ID_TAKEN = ValidationError("This id is already in use.", code="id.taken")


def _broke_a_primary_key(clash: IntegrityError) -> bool:
    # PostgreSQL names the broken rule, a primary key "<table>_pkey": the kipimo's or the price's own id, found by the
    # rule's name, never by its message's words, as _insert_product finds the name's.
    cause = clash.__cause__
    return isinstance(cause, psycopg.errors.UniqueViolation) and cause.diag.constraint_name in {
        f"{SellingUnit._meta.db_table}_pkey",
        f"{Price._meta.db_table}_pkey",
    }


def change_product(
    product: Product,
    *,
    version: int,
    name: str,
    other_names: Sequence[str],
    base_unit: str,
    barcodes: Sequence[str],
    tracks_batches: bool,
    prescription_only: bool,
    tags: Sequence[Tag],
    by: StaffMember | None,
) -> Product:
    """Change a product's own fields and its tags, all of them as the form sends them, unless someone else changed it
    since `version` was read (02 §1). `tags`: every tag it carries from now on; a tag left out is switched off, never
    deleted (rule 7). `by`: who changes it, with product.manage on every side it is sold on (Jack, CAT-1: B), as a tag
    changes how every side's counter finds it; None for the system or the superuser. Refuses an archived product
    (product.archived), and what add_product's tables refuse. The base unit is kept once a selling unit, a buying price
    or a stock line counts in it (product.base_unit_fixed; Jack: A, CAT-2's review; STK-1's review); the batches change
    freely until the stock moves, and are kept from then on (product.batches_fixed, STK-1, S3). Returns the product as
    saved."""
    _check_tags_of(product.shop_id, tags)
    with recording_changes(product.shop_id):
        # editing() checks who acts belongs to the shop (T1), locks the product's row, refuses a stale version, and
        # after the block checks the row (full_clean) and saves it with the next version. A rename that meets another's
        # same name at the same second is said beside the name (CAT-9): editing() is a savepoint of its own, so the
        # clash leaves this block whole for the refusal to travel up.
        with _name_taken_beside_the_name(), editing(product, version=version, by=by) as fresh:
            # Who may first, so someone without the key learns nothing about the product, not even that it is archived.
            require_on_every_side(by, fresh, keys=(Permission.PRODUCT_MANAGE,))
            _check_seed_product_fixed_on_demo(fresh, by)
            _check_active(fresh)
            # Once a kipimo, a buying price or a stock line counts in it, the base unit stays, or the bag of 50 kg would
            # silently be 50 L (base_unit_fixed, Jack: A, CAT-2's review; S2, STK-1's review): the same answer Badilisha
            # reads to show it as words (CAT-9). Read under the product's lock, which every action that adds any of the
            # three holds (a posting too), so none comes between. The same unit sent again is no change.
            if base_unit != fresh.base_unit_id and base_unit_fixed(fresh):
                raise ValidationError(
                    {
                        "base_unit": ValidationError(
                            "The base unit is kept once a selling unit or a buying price counts in it.",
                            code="product.base_unit_fixed",
                        )
                    }
                )
            # Once a line of its stock is in the book, whether it tracks batches stays (batches_fixed, STK-1, S3): a
            # book whose old lines name no lot can't start needing one. Read under the product's lock, which every
            # posting of its stock takes too, so no first line comes between. The same value sent again is no change.
            if tracks_batches != fresh.tracks_batches and batches_fixed(fresh):
                raise ValidationError(
                    {
                        "tracks_batches": ValidationError(
                            "Batches can't be switched on or off once the product's stock has moved.",
                            code="product.batches_fixed",
                        )
                    }
                )
            fresh.name = name
            fresh.other_names = list(other_names)
            fresh.base_unit_id = base_unit
            fresh.barcodes = list(barcodes)
            fresh.tracks_batches = tracks_batches
            fresh.prescription_only = prescription_only
        # After editing() ends, at the block's own level, never inside it: that part could roll back alone, and leave a
        # line for a change never saved (apps/core/changes.py).
        record_change(fresh)
        # The product's row is still locked, until the block commits: its tags change under the same check.
        _set_tags(fresh, tags, by)
    return fresh


def archive_product(product: Product, *, version: int, reason: str, by: StaffMember | None) -> Product:
    """Take a product out of the lists and every side's counter (02 §6): "Haiuzwi tena". Never deleted (rule 7): its
    row stays, a sale's line or a count may name it, and it can be brought back. `by`: who archives it, with
    product.manage on every side it is sold on, as it vanishes from each; None for the system or the superuser. Who,
    when and why go in the audit trail (02 §13). Refuses no reason (product.reason_required), one archived already
    (product.archived) and a stale version. Returns the product as saved."""
    return _set_status(
        product,
        version=version,
        reason=reason,
        by=by,
        to=ProductStatus.ARCHIVED,
        action=AuditAction.PRODUCT_ARCHIVE,
        # The laptops drop it at their next pull (SYNC-1).
        op=ChangeOp.ARCHIVE,
    )


def bring_back_product(product: Product, *, version: int, reason: str, by: StaffMember | None) -> Product:
    """Put an archived product back in the lists, on the sides it was sold on when archived (02 §6). `by`: who brings
    it back, with product.manage on every one of those sides; None for the system or the superuser. Who, when and why
    go in the audit trail. Refuses no reason (product.reason_required), one not archived (product.not_archived), a
    name an active product took since (product.name_taken), and a stale version. Returns the product as saved."""
    return _set_status(
        product,
        version=version,
        reason=reason,
        by=by,
        to=ProductStatus.ACTIVE,
        action=AuditAction.PRODUCT_BRING_BACK,
        op=ChangeOp.UPSERT,
    )


# Why a photo's file went, when a newer photo took its place: a code, not words, as the system has no language of its
# own (ADR-0040), as a worker's (staff.photo_replaced, apps/people/services.py).
PHOTO_REPLACED = "product.photo_replaced"


def set_product_photo(
    product: Product, *, photo_id: uuid.UUID, instead_of: uuid.UUID | None, content: bytes, by: StaffMember | None
) -> Product:
    """Set the photo a product shows, on its page and its box on Bidhaa (CAT-8): a first one, or a new one in the old
    one's place, whose file then goes, while its row stays, saying who added it and who replaced it. `photo_id`: the
    photo's id, made on the phone (ADR-0007), so a photo sent twice is one photo. `instead_of`: the photo the one
    acting saw, None for none; another one shows by now, or none does: refused (VersionConflict, 409
    version_conflict), as nobody replaces a photo they never saw (PPL-9's rule). `content`: the file itself, a JPEG or
    a WebP of 1 MB at most. `by`: who sets it, with product.manage on every side it is sold on, as Badilisha (Jack,
    CAT-8); None for the system, as the demo's seed sets its drawn photos. Refuses a new photo of a stopped product
    (product.archived), and every person on the demo (demo.product_photos_fixed). The product's version stays as it is.
    Returns the product as saved."""
    _check_person_of(product.shop_id, by, "set_product_photo")
    # T1: the product's shop is the one open, said as such before the product is read, which through another shop's
    # guard would only find no such product. The removal's recording_changes block asks it the same way.
    _check_shop_open(product.shop_id)
    # One transaction for the photo's row, its file, the product that names it and the laptops' line: all, or none.
    # A plain atomic() around the blocks, as a worker's photo's (PPL-9): the line's block must sit inside the photo's,
    # below, and the product's lock must be held from before both. _acting(by): the edit history names the same person
    # on the photo's lines as on the product's, even outside an office visit (02 v1.7).
    with transaction.atomic(), _acting(by):
        fresh = _lock(product.pk)
        # Who may first, so someone without the key learns nothing about the product, not even that it is stopped.
        require_on_every_side(by, fresh, keys=(Permission.PRODUCT_MANAGE,))
        _check_photos_kept_on_demo(by)
        # Sent before? Asked before whether the product is still sold: a copy sent again after a lost answer is the
        # photo already kept, so it is answered as the first was, even if the product was stopped meanwhile (ADR-0007).
        # Read with the product locked: of two copies of one photo sent at the same moment, the second waits for the
        # first, then finds its row here. Through the guarded manager, so another shop's row is not seen: its id clashes
        # at the insert, and the route answers id.taken, as for this shop's own below.
        sent_before = Attachment.objects.filter(pk=photo_id).first()
        if sent_before is not None:
            if sent_before.kind != AttachmentKind.PRODUCT_PHOTO or sent_before.subject_id != fresh.pk:
                # A row of this shop that is no photo of this product: never shown as Pumba's, as the lick's block on
                # Pumba's box would sell the wrong thing. The answer says nothing about that row.
                raise ValidationError({"id": ValidationError("This id is already in use.", code="id.taken")})
            # The same photo again, after an answer that was lost: nothing changes, and that it is the same file is
            # checked (attachment.file_differs). Whether it still shows isn't asked: a copy stuck on a slow network may
            # arrive after a newer photo took its place, or after it was taken off, and must never bring it back.
            receive_attachment_file(photo_id, content=content)
            return fresh
        # A new photo, though, is a change: a stopped product gets none (CAT-9), as it shows on no screen.
        _check_active(fresh)
        # After the repeat's answer above, as a photo sent again still names the one its page showed, which it replaced
        # itself the first time. Asked under the product's lock: the replaced photo's file would be gone for good, so a
        # copy held up by a slow network must never reach a newer photo.
        if fresh.photo_id != instead_of:
            raise VersionConflict()
        old = fresh.photo
        # The photo's row, then the product that names it, then the old photo's end, then the laptops' line, whose
        # block numbers it as it ends, and the new photo's file last, as its own block ends: a failure before it leaves
        # no file that no row names (PPL-14's review). So the line's block is inside the photo's, not around it.
        with (
            adding_attachment(
                id=photo_id, kind=AttachmentKind.PRODUCT_PHOTO, subject=fresh, content=content, by=by
            ) as photo,
            recording_changes(fresh.shop_id),
        ):
            _save_photo(fresh, photo)
            if old is not None:
                # Nothing shows the old photo any more: its file goes after the commit, so a rollback never leaves its
                # row naming a file that is gone (remove_attachment_file).
                remove_attachment_file(old, reason=PHOTO_REPLACED, by=by)
            # The laptops' copy of the catalog (CAT-6) hears of it at its next pull, once this is committed.
            record_change(fresh)
    return fresh


def remove_product_photo(
    product: Product, *, photo_id: uuid.UUID | None, reason: str, by: StaffMember | None
) -> Product:
    """Take off the photo a product shows (CAT-8): its file goes for good, and its row keeps who, when and why (rule
    7). `photo_id`: the photo the one acting saw; another one shows by now: refused (VersionConflict, 409
    version_conflict), as nobody takes off a photo they never saw. A product with no photo stays as it is: of two
    people taking it off at once, the second finds what he wanted done. `reason`: why, required
    (product.reason_required). `by`: as for set_product_photo. Returns the product as saved."""
    _check_person_of(product.shop_id, by, "remove_product_photo")
    with recording_changes(product.shop_id), _acting(by):
        fresh = _lock(product.pk)
        require_on_every_side(by, fresh, keys=(Permission.PRODUCT_MANAGE,))
        _check_photos_kept_on_demo(by)
        _check_active(fresh)
        # T3: always why, beside the reason's box, as a stop asks (CAT-9).
        if not reason.strip():
            raise ValidationError({"reason": ValidationError("A reason is required.", code="product.reason_required")})
        photo = fresh.photo
        if photo is None:
            return fresh
        # Asked under the product's lock, so a photo set at this same moment comes first and is seen here, or waits.
        # Its file would be gone for good, so a tap held up by a slow network must never reach a newer photo (PPL-9).
        if photo.pk != photo_id:
            raise VersionConflict()
        _save_photo(fresh, None)
        remove_attachment_file(photo, reason=reason, by=by)
        # At the block's own level: the removal's own atomic() above has ended.
        record_change(fresh)
    return fresh


def _save_photo(product: Product, photo: Attachment | None) -> None:
    # Only the photo's column: the version stays, as for a worker's photo (PPL-9), so a Badilisha half-typed on another
    # screen still saves. Nothing else of the product changes, so there is nothing for full_clean to check that the
    # services above haven't.
    product.photo = photo
    product.save(update_fields=["photo"])


def _acting(by: StaffMember | None) -> AbstractContextManager[None]:
    # `by` told to PostgreSQL for the block, so the edit history's lines name the person, even outside a visit (02 v1.7,
    # apps/core/acting.py); with `by` None, the system acts, and nobody is told.
    return acting_as(by) if by is not None else nullcontext()


def _check_photos_kept_on_demo(by: StaffMember | None) -> None:
    # Jack, CAT-8: A. On the demo every visitor logs in as Meneja (OPS-3), so a photo one saved would show to every
    # visitor after, until the next morning's seed, whatever is in it: a real person's face, or worse. So no person's
    # photo is kept there, for the seed's products and a visitor's own alike; the page shows the photo to the visitor
    # who took it, and sends nothing. The system may, as the seed sets its own drawn photos (Jack, CAT-8: A). Asked
    # after who may, as the seed's products' lock is.
    if settings.DEMO_SEED and by is not None:
        raise ValidationError("On the demo, no product's photo is kept.", code="demo.product_photos_fixed")


def put_on_side(
    product: Product,
    side: Side,
    *,
    row_id: uuid.UUID,
    by: StaffMember | None,
    shelf_label: str = "",
    reorder_level: Decimal | None = None,
    reorder_qty: Decimal | None = None,
) -> ProductSide:
    """Put a product on one more side (02 §6): Dawa's dewormer on Vyakula too. `row_id`: the client's (ADR-0007), as
    for every row a person makes, so a form sent twice makes one row (CreateOnceMixin, CAT-4). `by`: who puts it
    there, with product.manage on that side alone, as it changes what that side sells and nothing on the others; None
    for the system or the superuser. Refuses an archived product (product.archived), a side it is on already, even
    switched off (product_side.taken: switch that row on with change_product_side), and a reorder level below 0 or an
    amount of 0, and on the demo the seed's products (demo.products_fixed). Returns the new row as saved."""
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("put_on_side was given a person of another shop.")
    if side.shop_id != product.shop_id:
        raise ShopMismatch("put_on_side was given a side of another shop.")
    with recording_changes(product.shop_id):
        fresh = _lock(product.pk)
        # Who may first, then the demo's seed and the product's state, as in every action here.
        _require_on(by, side)
        _check_seed_product_fixed_on_demo(fresh, by)
        _check_active(fresh)
        row = ProductSide(
            id=row_id,
            shop_id=fresh.shop_id,
            product=fresh,
            side=side,
            shelf_label=shelf_label,
            reorder_level=reorder_level,
            reorder_qty=reorder_qty,
            created_by=by,
        )
        row.full_clean()
        row.save(force_insert=True)
        record_change(row)
    return row


def change_product_side(
    row: ProductSide,
    *,
    version: int,
    sold_here: bool,
    shelf_label: str,
    reorder_level: Decimal | None,
    reorder_qty: Decimal | None,
    by: StaffMember | None,
) -> ProductSide:
    """Change a product's row on one side, all of it as the form sends it, unless someone else changed it since
    `version` was read (02 §1): its shelf label, when to buy more, and whether the side sells it. `by`: who changes it,
    with product.manage on that side alone; None for the system or the superuser. Refuses an archived product
    (product.archived), taking it off its last side (product.last_side: archive it instead), a reorder level below 0 or
    an amount of 0, a stale version, and on the demo the seed's products (demo.products_fixed). Returns the row as
    saved."""
    with recording_changes(row.shop_id):
        # The product's row first, then this one (editing() locks it): the order every action here keeps.
        product = _lock(row.product_id)
        # Who may first, then the product's state. The row's side never changes, so the copy handed in names it.
        _require_on(by, row.side)
        _check_seed_product_fixed_on_demo(product, by)
        _check_active(product)
        with editing(row, version=version, by=by) as fresh:
            if fresh.sold_here and not sold_here:
                # Off its last side, a product is sold nowhere, and "every side it is sold on" would ask nobody's key.
                others = ProductSide.objects.filter(product_id=fresh.product_id, sold_here=True).exclude(pk=fresh.pk)
                if not others.exists():
                    raise ValidationError(
                        {
                            "sold_here": ValidationError(
                                "A product is sold on one side at least. Archive it instead.", code="product.last_side"
                            )
                        }
                    )
            fresh.sold_here = sold_here
            fresh.shelf_label = shelf_label
            fresh.reorder_level = reorder_level
            fresh.reorder_qty = reorder_qty
        record_change(fresh)
    return fresh


def add_tag(
    shop: Shop,
    *,
    tag_id: uuid.UUID,
    group: str,
    name: str,
    by: StaffMember | None,
    synonyms: Sequence[str] = (),
) -> Tag:
    """Add one of the shop's words (02 §6): Kupe, a use, with "ticks". `tag_id`: the client's (ADR-0007). `by`: who adds
    it, with product.manage on a side at least, as a new word changes no product until one carries it; None for the
    system or the superuser. Refuses, beside their boxes, no name (tag.name_blank), a name its group has
    (tag.name_taken), a group not of the four. Returns the tag as saved."""
    if by is not None and by.shop_id != shop.pk:
        raise ShopMismatch("add_tag was given a person of another shop.")
    with recording_changes(shop):
        require_on_a_side_at_least(by, keys=(Permission.PRODUCT_MANAGE,))
        tag = Tag(id=tag_id, shop=shop, group=group, name=name, synonyms=list(synonyms), created_by=by)
        # Trims the name and tidies the synonyms (Tag.clean), then the table's rules, each with its code.
        tag.full_clean()
        # Two adds of one name at the same second both pass full_clean; the table refuses the second, said beside the
        # name (CAT-10, CAT-4's race note). Its own savepoint, so the refusal leaves the block whole.
        with _name_taken_beside_the_name(_TAG_NAME_RULE), transaction.atomic():
            tag.save(force_insert=True)
        record_change(tag)
    return tag


def change_tag(tag: Tag, *, version: int, name: str, synonyms: Sequence[str], by: StaffMember | None) -> Tag:
    """Change a tag's name and synonyms, as the form sends them, unless someone else changed it since `version` was read
    (02 §1). `by`: who changes it, with product.manage on every side of the shop, as it changes how every product
    carrying it is found, on any side; None for the system or the superuser. Its group stays: a word moved to another
    group is another tag. Refuses what add_tag's table refuses, a stale version, and on the demo the seed's tags
    (demo.tags_fixed). A person of another shop is refused by editing(), as a bug (T1). Returns the tag as saved."""
    with recording_changes(tag.shop_id):
        # A rename races an add of the same name as two adds do: said beside the name, the tag left as it was.
        with _name_taken_beside_the_name(_TAG_NAME_RULE), editing(tag, version=version, by=by) as fresh:
            # Who may first, then the demo's seed, as in every product action here.
            require_on_every_side_of_the_shop(by, fresh.shop_id, keys=(Permission.PRODUCT_MANAGE,))
            _check_seed_tag_fixed_on_demo(fresh, by)
            fresh.name = name
            fresh.synonyms = list(synonyms)
        record_change(fresh)
    return fresh


def add_selling_unit(
    product: Product,
    *,
    unit_id: uuid.UUID,
    name: str,
    word_one: str,
    word_many: str,
    factor: Decimal,
    by: StaffMember | None,
    is_weighed: bool = False,
    barcode: str = "",
) -> SellingUnit:
    """Add a way of selling a product (02 §6, CAT-2): Pumba's "Mfuko 50 kg", words "mfuko" and "mifuko", `factor` 50 (kg
    in one bag). `unit_id`: the client's (ADR-0007), so a form sent twice makes one unit (CreateOnceMixin, CAT-4). The
    product's first unit is its default, the counter's first pick. `by`: who adds it, with product.manage on every side
    the product is sold on, as the bag is sold on each of them; None for the system or the superuser. Refuses an
    archived product (product.archived), and what the table refuses: beside its box, a blank name or word
    (selling_unit.name_blank, selling_unit.word_blank) and a size of 0 or less (selling_unit.factor_invalid), and
    beside the name too, a name another active unit of the product has (selling_unit.name_taken, filed there by
    SellingUnit.validate_constraints, CAT-11).
    On the demo it refuses the seed's products (demo.products_fixed). The size is kept as written from here on (P1): a
    new size is a new unit. Returns the unit as saved."""
    # T1: a person of another shop is a bug in the calling code, never a person's mistake, as in add_product.
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("add_selling_unit was given a person of another shop.")
    with recording_changes(product.shop_id):
        fresh = _lock(product.pk)
        # Who may first, then the demo's seed and the product's state, as in every action here.
        require_on_every_side(by, fresh, keys=(Permission.PRODUCT_MANAGE,))
        _check_seed_product_fixed_on_demo(fresh, by)
        _check_active(fresh)
        # The first unit is the default: the counter always has a first pick. Read under the product's lock, which every
        # action on a unit holds, so two units added at once can't both find no default.
        has_default = SellingUnit.objects.filter(product_id=fresh.pk, is_default=True).exists()
        unit = SellingUnit(
            id=unit_id,
            shop_id=fresh.shop_id,
            product=fresh,
            name=name,
            word_one=word_one,
            word_many=word_many,
            factor=factor,
            is_weighed=is_weighed,
            barcode=barcode,
            is_default=not has_default,
            created_by=by,
        )
        # The table's checks first, so a person gets a code beside the box (ADR-0032); it trims the words. An INSERT,
        # never an UPDATE: an id another row holds clashes, loudly (03 §5.4).
        unit.full_clean()
        unit.save(force_insert=True)
        record_change(unit)
    return unit


def change_selling_unit(
    unit: SellingUnit,
    *,
    version: int,
    name: str,
    word_one: str,
    word_many: str,
    is_weighed: bool,
    barcode: str,
    status: str,
    by: StaffMember | None,
) -> SellingUnit:
    """Change a selling unit, all of it as the form sends it, unless someone else changed it since `version` was read
    (02 §1): its name, its two words, whether it is weighed, its barcode, and its status, archived or active again. No
    size: it is kept as first written (P1), and a size typed wrong is a new unit, the old one archived. No reason to
    archive, as for a side switched off (Jack, CAT-1's review: B): the edit history keeps who and when. `by`: who
    changes it, with product.manage on every side the product is sold on; None for the system or the superuser.
    Refuses an archived product (product.archived), archiving the default (selling_unit.default_archived: make another
    the default first), what add_selling_unit's table refuses, a stale version, and on the demo the seed's products
    (demo.products_fixed). Returns the unit as saved."""
    # T1, first, as in add_selling_unit: a person of another shop is a bug in the calling code, said as one even for a
    # product on no side, where the key's check would answer permission_denied.
    _check_person_of(unit.shop_id, by, "change_selling_unit")
    with recording_changes(unit.shop_id):
        # The product's row first, then this one (editing() locks it): the order every action here keeps.
        product = _lock(unit.product_id)
        require_on_every_side(by, product, keys=(Permission.PRODUCT_MANAGE,))
        _check_seed_product_fixed_on_demo(product, by)
        _check_active(product)
        with editing(unit, version=version, by=by) as fresh:
            # The default is the counter's first pick: archived, the counter would have none. Read from the copy under
            # the lock, as a default moved a moment ago counts. Beside the status's box, before the table's own rule
            # answers for the whole row.
            if status == SellingUnitStatus.ARCHIVED and fresh.is_default:
                raise ValidationError(
                    {
                        "status": ValidationError(
                            "The default unit can't be archived. Make another the default first.",
                            code="selling_unit.default_archived",
                        )
                    }
                )
            fresh.name = name
            fresh.word_one = word_one
            fresh.word_many = word_many
            fresh.is_weighed = is_weighed
            fresh.barcode = barcode
            fresh.status = status
        # After editing() ends, at the block's own level (apps/core/changes.py).
        record_change(fresh)
    return fresh


def make_default_unit(unit: SellingUnit, *, version: int, by: StaffMember | None) -> SellingUnit:
    """Make a unit its product's default, the counter's first pick (CAT-2): most customers buy pumba by the kilo, so the
    kilo comes first. The old default stops being it in the same action, as the table keeps one per product. `by`: who
    does it, with product.manage on every side the product is sold on; None for the system or the superuser. Refuses an
    archived product (product.archived), an archived unit (selling_unit.archived: bring it back first), a stale
    version, and on the demo the seed's products (demo.products_fixed). The default already: nothing changes. Returns
    the unit as saved."""
    _check_person_of(unit.shop_id, by, "make_default_unit")
    with recording_changes(unit.shop_id):
        product = _lock(unit.product_id)
        require_on_every_side(by, product, keys=(Permission.PRODUCT_MANAGE,))
        _check_seed_product_fixed_on_demo(product, by)
        _check_active(product)
        # Every action on a unit holds its product's lock, so the units read here stay as read until the commit.
        current = SellingUnit.objects.get(pk=unit.pk)
        # A stale copy refused before anything is written (02 §1), the old default included: the person read the unit
        # before someone else changed it, so they may be choosing from what they no longer see. editing() below asks the
        # same again, which then always passes.
        if current.version != version:
            raise VersionConflict()
        if current.status == SellingUnitStatus.ARCHIVED:
            raise ValidationError("The unit is archived. Bring it back first.", code="selling_unit.archived")
        if current.is_default:
            # Nothing to move: no line, no new version, as a tag already on a product is left alone.
            return current
        # The old default first, at the block's own level, so the table's rule of one default never sees two.
        for old in SellingUnit.objects.filter(product_id=product.pk, is_default=True):
            with editing(old, version=old.version, by=by) as switched:
                switched.is_default = False
            record_change(switched)
        with editing(unit, version=version, by=by) as fresh:
            fresh.is_default = True
        record_change(fresh)
    return fresh


def set_price(
    unit: SellingUnit,
    *,
    price_id: uuid.UUID,
    retail: Decimal,
    effective_from: dt.date,
    by: StaffMember | None,
    jumla: Decimal | None = None,
    floor: Decimal | None = None,
    note: str = "",
) -> Price:
    """Give a selling unit a new price from the day `effective_from` on: one new Price row (02 §6, CAT-2), E2's bag at
    65,000 retail, 62,000 jumla, floor 60,000. A raise is a new row from its day; a price typed wrong is mended by a new
    one for the same day, which counts, as the row written last (price_on). `jumla` None: no jumla price; `floor` None:
    no bargaining. `price_id`: the client's (ADR-0007), so a form sent twice makes one row (CAT-5). `by`: who sets it,
    with price.change on every side the product is sold on, as one price serves every side (spec §6; Jack, CAT-1: B);
    None for the system or the superuser. Refuses an archived product (product.archived) or unit
    (selling_unit.archived); then, all together, each beside its box: a day before the shop's today (price.date_past),
    an amount that isn't whole shillings above 0, and floor ≤ jumla ≤ retail broken (P2); on the demo, a person's price
    from today on a seed's product (demo.prices_from_tomorrow) and a person's note (demo.no_note), CAT-5. Returns the
    price as saved."""
    # T1: a person of another shop is a bug in the calling code, never a person's mistake, as in add_product.
    if by is not None and by.shop_id != unit.shop_id:
        raise ShopMismatch("set_price was given a person of another shop.")
    with recording_changes(unit.shop_id):
        # The product's row first, as every action here: the sides the key is asked on stay the sides it is sold on
        # until the price is saved.
        product = _lock(unit.product_id)
        # Who may first, then the product's state and the unit's, as in every action here.
        require_on_every_side(by, product, keys=(Permission.PRICE_CHANGE,))
        _check_active(product)
        # Read under the product's lock, which every action on a unit holds, so it can't be archived meanwhile.
        if SellingUnit.objects.get(pk=unit.pk).status == SellingUnitStatus.ARCHIVED:
            raise ValidationError("The unit is archived. Bring it back first.", code="selling_unit.archived")
        row = Price(
            id=price_id,
            shop_id=unit.shop_id,
            selling_unit_id=unit.pk,
            retail=retail,
            jumla=jumla,
            floor=floor,
            effective_from=effective_from,
            # Spaces around a note say nothing, and "  " is no note.
            note=note.strip(),
            created_by=by,
        )
        # The service's own rule, then the row's, so a person who made several mistakes sees them all at once, each
        # beside its box (ADR-0040), as set_setting does.
        errors: dict[str, list[ValidationError]] = {}
        _check_price_day_and_note(product, by, effective_from=effective_from, note=note, errors=errors)
        try:
            # Price.clean() holds the amounts' own checks, which a plain save skips: only full_clean asks them.
            row.full_clean()
        except ValidationError as refused:
            for field, field_errors in refused.error_dict.items():
                errors.setdefault(field, []).extend(field_errors)
        if errors:
            raise ValidationError(errors)
        # An INSERT, never an UPDATE: an id another row holds clashes, loudly (03 §5.4); the table refuses an UPDATE
        # anyway (AppendOnly). Its line tells the laptops at their next pull, and they switch on its day (03 §5.8).
        row.save(force_insert=True)
        record_change(row)
    return row


def set_cost(
    product: Product,
    *,
    cost_id: uuid.UUID,
    cost: Decimal,
    effective_from: dt.date,
    by: StaffMember | None,
) -> ProductCost:
    """Type a product's buying price by hand, per base unit, from the day `effective_from` on: one new ProductCost row
    (02 §6, CAT-2), pumba at 1,100 a kg. A delivery (STK-3) and the import (DATA-4) write theirs through services of
    their own. A price typed wrong is mended by a new one for the same day, which counts. `cost_id`: the client's
    (ADR-0007). `by`: who types it, with both cost.view and price.change on every side the product is sold on, as
    seeing pay needs both keys (WAGE-1): typing what one can't see, or seeing without the key to set prices, is not
    enough; None for the system or the superuser. Refuses an archived product (product.archived); then, together,
    each beside its box: a day before the shop's today (product_cost.date_past), an amount that isn't whole shillings
    above 0 (product_cost.amount_invalid); on the demo, a person's buying price from today on a seed's product
    (demo.prices_from_tomorrow), CAT-5. Returns the buying price as saved."""
    # T1: a person of another shop is a bug in the calling code, never a person's mistake, as in add_product.
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("set_cost was given a person of another shop.")
    # And the product's shop is the one open, as recording_changes asks of every other action here: this one opens no
    # such block, so it asks itself, before anything is read.
    _check_shop_open(product.shop_id)
    # One transaction, so the product's lock holds until the row is saved. Not a recording_changes block: a buying
    # price writes no line in the change log, as no laptop may ever hold one (02 §17), as for a pay rate (set_pay_rate).
    with transaction.atomic():
        fresh = _lock(product.pk)
        require_on_every_side(by, fresh, keys=(Permission.COST_VIEW, Permission.PRICE_CHANGE))
        _check_active(fresh)
        row = ProductCost(
            id=cost_id,
            shop_id=fresh.shop_id,
            product=fresh,
            cost=cost,
            effective_from=effective_from,
            source=CostSource.MANUAL,
            created_by=by,
        )
        errors: dict[str, list[ValidationError]] = {}
        # Never before the shop's today: a buying price for a day gone by would change the profit of sales already
        # made, which copied theirs (SALE-2, T4), so a report would no longer match them.
        today = shop_today(fresh.shop)
        if effective_from < today:
            errors["effective_from"] = [
                ValidationError("A new buying price can't start before today.", code="product_cost.date_past")
            ]
        else:
            _check_demo_price_day(fresh, by, effective_from=effective_from, today=today, errors=errors)
        try:
            row.full_clean()
        except ValidationError as refused:
            for field, field_errors in refused.error_dict.items():
                errors.setdefault(field, []).extend(field_errors)
        if errors:
            raise ValidationError(errors)
        row.save(force_insert=True)
    return row


def _set_status(
    product: Product,
    *,
    version: int,
    reason: str,
    by: StaffMember | None,
    to: ProductStatus,
    action: AuditAction,
    op: ChangeOp,
) -> Product:
    # Archive and bring back are one change each way: the status, its audit line with who and why, and its change line.
    was = ProductStatus.ACTIVE if to == ProductStatus.ARCHIVED else ProductStatus.ARCHIVED
    with recording_changes(product.shop_id):
        # A bring-back takes the name back, so it meets an add or a rename of the same name at the same second as a
        # rename does (CAT-9); an archive frees the name, and never clashes.
        with _name_taken_beside_the_name(), editing(product, version=version, by=by) as fresh:
            # Who may first, so someone without the key learns nothing about the product: not its status, nor that a
            # reason is missing. Asked on the sides it is sold on now: an archived product keeps its rows as they were,
            # so bringing it back asks the same sides archiving did.
            require_on_every_side(by, fresh, keys=(Permission.PRODUCT_MANAGE,))
            _check_seed_product_fixed_on_demo(fresh, by)
            if fresh.status != was:
                # An archived product archived again, or an active one brought back: a line for nothing.
                code = "product.archived" if was == ProductStatus.ACTIVE else "product.not_archived"
                raise ValidationError(f"The product is not {was}.", code=code)
            # T3: always why, beside the reason's box; audit() keeps it, trimmed. Asked inside the lock, after who may,
            # and a refusal here changes nothing: the block takes it all back.
            if not reason.strip():
                raise ValidationError(
                    {"reason": ValidationError("A reason is required.", code="product.reason_required")}
                )
            # The status changes only here, and full_clean, after the block, checks the name is free again
            # (product.name_taken), as archiving freed it for another.
            fresh.status = to
        # Inside the block's transaction, after the save, as audit() asks: the change and its line together or not at
        # all.
        audit(action=action, subject=fresh, reason=reason, by=by, before={"status": was}, after={"status": to})
        record_change(fresh, op)
    return fresh


def _insert_product(product: Product) -> None:
    # An INSERT, never an UPDATE: an id another row holds clashes, loudly (03 §5.4), and CreateOnceMixin tells a twin
    # from a stranger by it (CAT-4). full_clean asked whether the name is free, but two people adding one name at the
    # same second each ask before the other has saved, so both find it free, and the table's rule refuses the second
    # (CAT-1's review). Said as the check says it, beside the name's box, never as a server error. Its own savepoint,
    # so the refusal leaves the block whole for the error to travel up, as a payslip's transaction number does
    # (apps/staffpay/services/payment.py).
    with _name_taken_beside_the_name(), transaction.atomic():
        product.save(force_insert=True)


# The table's rule of one active product per name, and of one tag per name in a group, by the names their Meta give
# them, each with what it says (the same words and codes as their full_clean's).
_NAME_RULE = "catalog_product_name_unique"
_TAG_NAME_RULE = "catalog_tag_name_unique"
_TAKEN = {
    _NAME_RULE: ("Another product of this shop has this name.", "product.name_taken"),
    _TAG_NAME_RULE: ("Another tag of this group has this name.", "tag.name_taken"),
}


@contextmanager
def _name_taken_beside_the_name(rule: str = _NAME_RULE) -> Iterator[None]:
    # The table's rule of one active product per name refused a save that full_clean let through, as another add,
    # rename or bring-back of the same name saved first, at the same second (CAT-1's review, CAT-4, CAT-9). Said as the
    # check says it, beside the name's box, never as a server error. The save inside must be in a savepoint of its own
    # (an atomic() or editing()), so the refusal leaves the outer block whole for the error to travel up. Found by the
    # rule's own name, as PostgreSQL names the broken rule (as id_taken does, apps/core/api/ids.py), never by the words
    # of its message, which a new version may say otherwise. Any other clash, an id taken among them, goes up as it
    # came. `rule`: a product's, unless a tag's is named (CAT-10), which says its own code.
    try:
        yield
    except IntegrityError as clash:
        cause = clash.__cause__
        if not (isinstance(cause, psycopg.errors.UniqueViolation) and cause.diag.constraint_name == rule):
            raise
        message, code = _TAKEN[rule]
        raise ValidationError({"name": [ValidationError(message, code=code)]}) from None


def _lock(product_id: uuid.UUID) -> Product:
    # The product's row, read again and locked until the transaction ends (FOR NO KEY UPDATE, as editing() locks): the
    # first step of every action on a side's row, so the sides a change was checked on stay the sides it lands on.
    return Product.objects.select_for_update(no_key=True).get(pk=product_id)


def _check_seed_product_fixed_on_demo(product: Product, by: StaffMember | None) -> None:
    # Jack, CAT-9: A. On the demo every visitor logs in as Meneja (OPS-3), who holds product.manage on every side. A
    # visitor who renamed the seed's Pumba "xxx", or stopped selling it, would spoil it for every other visitor until
    # the next morning's seed. The seed's products are those the system made, with no one named as their adder: the seed
    # passes no `by`, while a visitor's add names Meneja. A product a visitor added can be changed, as trying that is
    # the point. Only for a person acting: the system, which is how the seed works, still may. Asked after who may, so
    # someone without the key learns nothing, not even that the product is the seed's; the same sign and the same rule
    # as the seed's people (demo.people_fixed, apps/people/services.py). A product's vipimo and its sides are part of it
    # (CAT-11): the five services that change them ask it too.
    if settings.DEMO_SEED and by is not None and product.created_by_id is None:
        raise ValidationError("On the demo, the products the seed made stay as they are.", code="demo.products_fixed")


def _check_price_day_and_note(
    product: Product,
    by: StaffMember | None,
    *,
    effective_from: dt.date,
    note: str,
    errors: dict[str, list[ValidationError]],
) -> None:
    """A new price's day and note, the same for every kipimo: asked by set_price, and by change_prices once before its
    vipimo, so a day gone by is said even when no kipimo gets as far as set_price (CAT-5's review). Added to
    `errors`, beside their boxes."""
    # Never before the shop's today: a row for a day gone by would say the bag cost what it never cost that day. The
    # sales of that day kept their own price anyway (T4). Today is still open: a mistake made this morning is fixed
    # with one more row for today, which wins (03 §9). The shop's today, not the server's, which runs in UTC.
    today = shop_today(product.shop)
    if effective_from < today:
        errors["effective_from"] = [ValidationError("A new price can't start before today.", code="price.date_past")]
    else:
        _check_demo_price_day(product, by, effective_from=effective_from, today=today, errors=errors)
    # On the demo a person's note isn't kept (CAT-5), as a setting's isn't: Historia ya bei shows it to every visitor,
    # signed by the shared Meneja.
    if settings.DEMO_SEED and by is not None and note.strip():
        errors["note"] = [ValidationError("On the demo, a note isn't kept.", code="demo.no_note")]


def _check_demo_price_day(
    product: Product,
    by: StaffMember | None,
    *,
    effective_from: dt.date,
    today: dt.date,
    errors: dict[str, list[ValidationError]],
) -> None:
    # Jack, CAT-5: the seed's prices start from tomorrow. On the demo every visitor is Meneja (OPS-3), with price.change
    # and cost.view on every side: a visitor who set the seed's Pumba at 10 shillings from today would sell it at 10 to
    # every visitor after them, on Bidhaa and on the demo's laptops, until the night's seed. From tomorrow it still
    # shows under the kipimo and on Historia ya bei, so the visitor sees it work, and the night's seed makes the shop
    # again within about the first hour of the day it starts: it runs at 00:30 in Arusha, and GitHub may start it up to
    # an hour late (.github/workflows/deploy-demo.yml). For that short while, in the night, it is the price, a risk a
    # rule's value takes too (demo.rules_from_tomorrow, SHOP-5). A product a visitor added is theirs:
    # any day from today. The seed's products are those with no adder, as _check_seed_product_fixed_on_demo reads them;
    # only a person acting, as the seed acts as the system. Added to `errors`, beside the day's box, so the person sees
    # it with the rest of their mistakes, never alone first.
    if settings.DEMO_SEED and by is not None and product.created_by_id is None and effective_from == today:
        errors["effective_from"] = [
            ValidationError("On the demo, a new price starts tomorrow or later.", code="demo.prices_from_tomorrow")
        ]


def _check_seed_tag_fixed_on_demo(tag: Tag, by: StaffMember | None) -> None:
    # CAT-10, as the seed's products (Jack, CAT-9: A): every visitor is Meneja, and one who renamed the seed's Kupe, or
    # took "dawa ya kupe" off it, would spoil the search for every other visitor until the next morning's seed. The
    # seed's tags are the system's, with no one named as their adder; a visitor's own can be changed. Only a person
    # acting: the system, the seed's way, still may. Adding asks nothing of it, as a new word changes no seed tag.
    if settings.DEMO_SEED and by is not None and tag.created_by_id is None:
        raise ValidationError("On the demo, the tags the seed made stay as they are.", code="demo.tags_fixed")


def _check_active(product: Product) -> None:
    # An archived product is out of the lists: a change would reach no screen, and come back as a surprise when it is
    # brought back. Bring it back first.
    if product.status == ProductStatus.ARCHIVED:
        raise ValidationError("The product is archived. Bring it back first.", code="product.archived")


def _check_person_of(shop_id: uuid.UUID, by: StaffMember | None, action: str) -> None:
    # T1: a person of another shop is a bug in the calling code, never a person's mistake: a server error.
    if by is not None and by.shop_id != shop_id:
        raise ShopMismatch(f"{action} was given a person of another shop.")


def _check_shop_open(shop_id: uuid.UUID) -> None:
    # T1, for an action that opens no recording_changes block, which asks the same: the row's shop is the one open, or
    # every shop is (a system job). Another shop's row is a bug in the calling code, said loudly (ADR-0022).
    open_shop = current_shop()  # raises NoShopSelected when no shop is open
    if open_shop is not ALL_SHOPS and open_shop != shop_id:
        raise ShopMismatch("The product belongs to another shop than the one open.")


def _require_on(by: StaffMember | None, side: Side) -> None:
    # product.manage on one side; nothing asked of the system or the superuser (by=None).
    if by is not None:
        require(by, Permission.PRODUCT_MANAGE, side)


def _check_tags_of(shop_id: uuid.UUID, tags: Sequence[Tag]) -> None:
    # T1: shop B's tag on shop A's product is a bug in the calling code, never a person's mistake: the route finds the
    # tags in the one shop open. A server error, before anything is read.
    if any(tag.shop_id != shop_id for tag in tags):
        raise ShopMismatch("A tag of another shop was given.")


def _set_tags(product: Product, tags: Sequence[Tag], by: StaffMember | None) -> None:
    # The product carries `tags` from now on, each once: a new one gets its link; one carried and now left out is
    # switched off, never deleted (rule 7); one taken off before and named again is switched on, its one row (never a
    # second). A link already as wanted is left alone, with no line. Called at the recording block's own level, after
    # the product's save, its row still locked, and its key already asked; each link's edit history keeps who and when.
    wanted = {tag.pk: tag for tag in tags}
    links = {link.tag_id: link for link in ProductTag.objects.filter(product_id=product.pk).order_by("pk")}
    for tag_id, tag in wanted.items():
        if tag_id not in links:
            link = ProductTag(shop_id=product.shop_id, product=product, tag=tag, created_by=by)
            link.full_clean()
            link.save(force_insert=True)
            record_change(link)
    for tag_id, link in links.items():
        is_on = tag_id in wanted
        if link.is_on != is_on:
            # Read under the product's lock, so its version is the one in the table.
            with editing(link, version=link.version, by=by) as switched:
                switched.is_on = is_on
            record_change(switched)
