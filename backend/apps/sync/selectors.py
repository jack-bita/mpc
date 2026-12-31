"""apps/sync/selectors.py — the rows a shop's devices keep a copy of, table by table, and the last change number their
copy is valid at (SYNC-2; 03 §6.1, §6.4).

One function per table the registry sends (apps/sync/registry.py), each answering "which of this shop's rows does a
device hold?": every side; the payment accounts in use; the people at work there; each rule's row in force today and
every later one; the shop's product list, in six tables, for the counter (CAT-6); its stock, the drugs' batches and
every total, so the counter knows what is on the shelf offline (STK-2); and the drawers' days that are open, so a drawer
opened on one laptop is open on the others (CASH-1). The bootstrap sends all of them (SYNC-2); the pull finds a changed
record among them, or learns that it left the lists (SYNC-3). What each row may show is the registry's fields, not this
file's. And the one photo a person's row may name, staff_photo, which a laptop asks for by its id (PPL-14). And the
change log's two reads: last_change_number, the cursor a copy is valid at, and changes_after, the lines a pull sends.
And where a laptop's own count stands, last_device_number, which the bootstrap sends so a laptop filled again counts on
(SYNC-8).

Each reads inside the shop it is given, which must be the one open (T1), and names it in its query too: under
system_context() the guard shows every shop's rows (03 §5.11).
"""

import uuid
from datetime import date

from django.db.models import F, Max, Prefetch, QuerySet

from apps.catalog.models import (
    Price,
    Product,
    ProductSide,
    ProductStatus,
    ProductTag,
    SellingUnit,
    SellingUnitStatus,
    Tag,
)
from apps.control.models import Attachment, AttachmentKind
from apps.core import settings_registry
from apps.core.models import Change
from apps.core.tenancy import ALL_SHOPS, ShopMismatch, current_shop
from apps.inventory.models import Batch, StockBalance
from apps.money.models import DrawerSession, DrawerSessionStatus
from apps.people.models import Device, StaffMember, StaffStatus
from apps.shops.models import PaymentAccount, PaymentAccountStatus, Setting, Shop, Side
from apps.shops.selectors import shop_today
from apps.sync.models import PushedDocument


def _check_open(shop: Shop) -> None:
    # T1: another shop open would show its own rows through the guard, and the shop filter below would leave none: a
    # device would get an empty shop without a word. A bug in the calling code, so a server error, as get_setting does.
    opened = current_shop()  # raises NoShopSelected when no shop is open
    if opened is not ALL_SHOPS and opened != shop.pk:
        raise ShopMismatch("A device's rows were asked for a shop that is not the one open.")


def last_change_number(shop: Shop) -> int:
    """The number of the shop's last change, or 0 for a shop with none: a cursor of 0 means nothing read yet, as numbers
    start at 1 (SYNC-1). A copy of the shop read after this holds every change up to it."""
    _check_open(shop)
    # The newest line, found from the end of the log's own index (core_change_one_per_seq: shop, then number), so the
    # read costs the same on a shop's first day and after years of changes.
    last = Change.objects.filter(shop=shop).order_by("-seq").values_list("seq", flat=True).first()
    return last or 0


def changes_after(shop: Shop, cursor: int, limit: int) -> list[tuple[int, str, uuid.UUID]]:
    """The shop's change log after `cursor`, oldest first, `limit` lines at most: each line's number, its table's code
    and its record's id (SYNC-3). Not its `op`: the pull sends each record as it is now, which says that by itself."""
    _check_open(shop)
    # The log's own index (core_change_one_per_seq: shop, then number) holds the lines in this very order, so the read
    # starts at the cursor and stops after `limit` lines: the same cost on a shop's first day and after years of sales.
    lines = (
        Change.objects.filter(shop=shop, seq__gt=cursor)
        .order_by("seq")
        .values_list("seq", "entity", "record_id")[:limit]
    )
    return list(lines)


def side_rows(shop: Shop) -> QuerySet[Side]:
    """Every side of the shop, by its letter. A Dawa laptop may sell on Vyakula too when the person's keys say so
    (02 §5), so a device holds them all; one not yet live is sent too, and the device leaves it off its screens."""
    _check_open(shop)
    return Side.objects.filter(shop=shop).order_by("code")


def payment_account_rows(shop: Shop) -> QuerySet[PaymentAccount]:
    """The accounts money can land in today, each with the sides it serves, by its letter: a side's drawer, a Lipa
    Namba. An archived one is never offered at a counter, so it isn't sent."""
    _check_open(shop)
    # The sides of every account in one more query, however many accounts, read through their links (PaymentAccountSide)
    # and the guard. Ordered by kind and name, so the list reads the same on every device.
    return (
        PaymentAccount.objects.filter(shop=shop, status=PaymentAccountStatus.ACTIVE)
        .prefetch_related(Prefetch("sides", queryset=Side.objects.order_by("code")))
        .order_by("kind", "name", "pk")
    )


def staff_rows(shop: Shop) -> QuerySet[StaffMember]:
    """The people at work at the shop, A to Z by full name: active and suspended. A suspended person is sent, marked so,
    so an offline laptop refuses their PIN as the server does (X2, SYNC-10). Someone who left can never log in here
    again, and someone the superuser switched off (User.is_active) can't while they stay so; neither is sent, so the
    laptop's PIN screen, which reads these rows, gives neither a tile (staff-picker.tsx)."""
    _check_open(shop)
    # The person in the same query, for the full name, language and font each row shows. Nickname next, then id, so
    # two people of one name keep one order, as on the PIN screen.
    return (
        StaffMember.objects.filter(shop=shop, user__is_active=True)
        .exclude(status=StaffStatus.LEFT)
        .select_related("user")
        .order_by("user__full_name", "display_name", "pk")
    )


def staff_photo(shop: Shop, photo_id: uuid.UUID) -> Attachment | None:
    """The photo `photo_id`, if the row of a person on a device's list names it now (StaffRecord's `photo`); else None,
    whatever it is: a photo a newer one replaced, a leaver's, that of someone with no PIN, a clock-in's, another shop's,
    or none at all (PPL-14)."""
    # Asked of the very rows the device holds, and, as StaffRecord does, of the people with a PIN alone, who have a tile
    # for their face to show on: so the photos it may read and the ones its rows name can't disagree, and a person who
    # leaves the list takes their face along. The job says which photo it shows, never the photo what it is
    # pinned to: a photo no job shows is nobody's face now. No index by photo is needed: the rows are one shop's few
    # people.
    #
    # And the photo is asked what it is, as no foreign key can hold the column to a worker's own photo (T1), and the
    # link is followed by the database, past the guard: a worker's photo, never a clock-in's, which must not be handed
    # to whoever stands at the laptop; of this shop; and of this very job. A job made to name another's, by a bug, shows
    # no face rather than a leaver's or another shop's (PPL-14's review).
    person = (
        staff_rows(shop)
        .filter(
            pin_changed_at__isnull=False,
            photo=photo_id,
            photo__kind=AttachmentKind.STAFF_PHOTO,
            photo__shop=shop,
            photo__subject_id=F("pk"),
        )
        .select_related("photo")
        .first()
    )
    return person.photo if person is not None else None


def setting_rows(shop: Shop) -> QuerySet[Setting]:
    """Each rule's row in force today, for the whole shop and for each side, and every row that starts later, by rule,
    then by day: an offline laptop then switches to next week's fine on its day (03 §5.8), and gets nothing a newer row
    has replaced. A rule with no row in force works at its default, which the bootstrap sends beside these."""
    _check_open(shop)
    return Setting.objects.filter(pk__in=_rows_in_force_or_later(shop, shop_today(shop))).order_by(
        "key", "effective_from", "created_at", "id"
    )


def _rows_in_force_or_later(shop: Shop, today: date) -> list[uuid.UUID]:
    # The ids of the rows a device needs, worked out as get_setting would answer on each day from today on
    # (apps/shops/selectors.py), so the two can't disagree.
    rules = settings_registry.REGISTRY
    # One row per rule, side and day: the one written last, as a fix is one more row for the same day (T2). DISTINCT ON
    # keeps the first row of each group in this order, so the newest is first; the same tie-break as get_setting's.
    # Oldest day first within each rule and side, for the loop below.
    newest_each_day = (
        Setting.objects.filter(shop=shop, key__in=list(rules))
        .order_by("key", "side_id", "effective_from", "-created_at", "-id")
        .distinct("key", "side_id", "effective_from")
        .values_list("id", "key", "side_id", "effective_from")
    )
    in_force: dict[tuple[str, uuid.UUID | None], uuid.UUID] = {}
    later: list[uuid.UUID] = []
    for row_id, key, side_id, day in newest_each_day:
        # A side's row of a rule kept for the whole shop: get_setting never reads it (Setting.clean() refuses it, but
        # code that saves without full_clean could write one), so no device should either.
        if side_id is not None and rules[key].scope is not settings_registry.Scope.SIDE:
            continue
        if day <= today:
            # Days come oldest first, so the last one seen by today is the one in force.
            in_force[(key, side_id)] = row_id
        else:
            later.append(row_id)
    return [*in_force.values(), *later]


# The shop's product list, for the counter (CAT-6), in six tables. Each keeps its rows by their own state, never their
# parent's: archiving Pumba writes a change line for Pumba alone, and stopping its kilo one for the kilo. Were Pumba's
# sides, tags, vipimo and prices kept to products on sale, a laptop filled while Pumba was archived would get none of
# them, and none would come when Pumba is brought back, as nothing writes their lines then. So they stay listed, and the
# laptop leaves them out by their product (CAT-1's note). A buying price is on no list (02 §17): it never leaves.


def tag_rows(shop: Shop) -> QuerySet[Tag]:
    """Every tag of the shop, by group then name: the counter's search reads a tag and its synonyms as the product's
    own words (CAT-7). A tag is never stopped yet (CAT-10), so all are sent."""
    _check_open(shop)
    return Tag.objects.filter(shop=shop).order_by("group", "name", "pk")


def product_rows(shop: Shop) -> QuerySet[Product]:
    """The shop's products on sale, A to Z. An archived one leaves the counter, so it isn't sent: its line goes as
    `archive` (apps/sync/pull.py), and comes again as `upsert` when it is brought back."""
    _check_open(shop)
    return Product.objects.filter(shop=shop, status=ProductStatus.ACTIVE).order_by("name", "pk")


def product_side_rows(shop: Shop) -> QuerySet[ProductSide]:
    """Where each product is sold: its row on each side it is sold on now. A side switched off (`sold_here` false)
    isn't sent, so that side's counter stops offering the product (CAT-11's note); switched on again, it comes back."""
    _check_open(shop)
    return ProductSide.objects.filter(shop=shop, sold_here=True).order_by("product_id", "side_id")


def product_tag_rows(shop: Shop) -> QuerySet[ProductTag]:
    """The tags on each product now. A tag taken off is switched off (`is_on` false), never deleted: it isn't sent."""
    _check_open(shop)
    return ProductTag.objects.filter(shop=shop, is_on=True).order_by("product_id", "tag_id")


def selling_unit_rows(shop: Shop) -> QuerySet[SellingUnit]:
    """Each kipimo in use, by product, smallest first. A stopped one isn't sold, so it isn't sent."""
    _check_open(shop)
    return SellingUnit.objects.filter(shop=shop, status=SellingUnitStatus.ACTIVE).order_by("product_id", "factor", "pk")


def price_rows(shop: Shop) -> QuerySet[Price]:
    """Each kipimo's price in force today, and every one that starts later, by kipimo then day: an offline laptop then
    sells at next week's price on its day with no sync, and gets nothing a newer row has replaced. Of a kipimo's prices,
    a stopped kipimo's too (see above). Worked out as price_on would answer on each day from today on
    (apps/catalog/selectors.py), as setting_rows does for a rule's rows."""
    _check_open(shop)
    return Price.objects.filter(pk__in=_prices_in_force_or_later(shop, shop_today(shop))).order_by(
        "selling_unit_id", "effective_from"
    )


def batch_rows(shop: Shop) -> QuerySet[Batch]:
    """Every batch of the shop, by product, soonest expiry first (an unknown one last), then lot: SALE-8 offers the
    earliest expiry first (S3). Kept by its own state, as CAT-6's lists are: an archived product's batches stay, and the
    laptop leaves them out by their product, so a product brought back has them at once."""
    _check_open(shop)
    return Batch.objects.filter(shop=shop).order_by("product_id", F("expiry_date").asc(nulls_last=True), "lot_number")


def stock_balance_rows(shop: Shop) -> QuerySet[StockBalance]:
    """Every stock total of the shop, a total at 0 included: a total left out at 0 would need an `archive` line each
    time a shelf runs empty, and the laptop must read "kilo 0", never the last number it had. Each with its location's
    side (`side`), as a laptop knows the shop's sides, not its stock locations: R1 has one location per side (ADR-0002),
    and a location never moves to another side. Read in the same query, so a page of totals asks no more. An archived
    product's totals stay, as its batches do."""
    _check_open(shop)
    return (
        StockBalance.objects.filter(shop=shop)
        .annotate(side=F("location__side"))
        .order_by("product_id", "location_id", "batch_id", "pk")
    )


def drawer_session_rows(shop: Shop) -> QuerySet[DrawerSession]:
    """Every drawer's day somebody opened that is still open, the oldest first (CASH-1): a laptop finds today's by its
    drawer and its date, and knows the drawer is open though another laptop opened it.

    A day of an earlier date nobody counted stays, whatever today is, so the list never depends on a clock, and a pull
    and a bootstrap can't disagree about it. It leaves once it is counted, so CASH-3, which adds that status, must keep
    today's counted day on the laptops some way: one that found none would ask to open the drawer again. A day a payment
    made, which nobody has opened, isn't sent: the laptop then asks for its opening, which is right."""
    _check_open(shop)
    return DrawerSession.objects.filter(shop=shop, status=DrawerSessionStatus.OPEN, opened_at__isnull=False).order_by(
        "business_date", "account_id"
    )


def _prices_in_force_or_later(shop: Shop, today: date) -> list[uuid.UUID]:
    # One row per kipimo and day: the one written last, as a same-day fix is one more row for the day (02 §6). DISTINCT
    # ON keeps the first row of each group in this order, so the newest is first; the tie-break is price_on's
    # (LATEST_FIRST). Oldest day first within each kipimo, for the loop below. One query, however many products: the
    # prices' own index (catalog_price_lookup: shop, kipimo, day) holds them nearly in this order. It reads every price
    # the shop ever had, and a pull page that names one price reads them all too, before the page's ids narrow them
    # (pull.py's _records_now), as setting_rows does for the rules: cheap for a shop's few thousand rows. If an import
    # writes many thousands (DATA-4), narrow this read to the kipimo asked for first.
    newest_each_day = (
        Price.objects.filter(shop=shop)
        .order_by("selling_unit_id", "effective_from", "-created_at", "-id")
        .distinct("selling_unit_id", "effective_from")
        .values_list("id", "selling_unit_id", "effective_from")
    )
    in_force: dict[uuid.UUID, uuid.UUID] = {}
    later: list[uuid.UUID] = []
    for row_id, unit_id, day in newest_each_day:
        if day <= today:
            # Days come oldest first, so the last one seen by today is the one in force.
            in_force[unit_id] = row_id
        else:
            later.append(row_id)
    return [*in_force.values(), *later]


def highest_pushed_number(device: Device) -> int:
    """The highest number among this laptop's records in the answer log, 0 for a laptop that sent none."""
    # T1: with another shop open, the guard would hide the laptop's lines and answer a quiet 0, and the laptop would
    # count again from #1. Refused loudly instead, as every read here.
    _check_open(device.shop)
    highest = PushedDocument.objects.filter(shop=device.shop_id, device=device).aggregate(highest=Max("device_seq"))[
        "highest"
    ]
    return highest or 0


def last_device_number(device: Device) -> int:
    """Where the laptop's count stands, the number its next record follows (SYNC-8): the one the server kept (SYNC-5),
    else the highest in the answer log, for a laptop that pushed before the server kept one, else 0.

    The bootstrap sends it. A browser that frees its storage wipes the laptop's database, its count with it, but keeps
    the key's cookie: the server's number is the one that survives, so a laptop filled again carries on from it and
    never numbers from 1 again, which would flag its records and take a sale's number twice (SYNC-5's note).

    Read without the lock the push takes (lock_device_numbers). A laptop filled for the first time saves nothing before
    its bootstrap, so it sends nothing meanwhile. One filled again may have another tab pushing as it asks, and get a
    number already behind its own: harmless, as the laptop keeps the larger of the two (bootstrap.ts).

    The row is read afresh rather than from `device`, which its caller may have loaded before a push moved the number.
    """
    _check_open(device.shop)
    kept = Device.objects.filter(shop=device.shop_id, pk=device.pk).values_list("last_device_seq", flat=True).get()
    return kept if kept is not None else highest_pushed_number(device)
