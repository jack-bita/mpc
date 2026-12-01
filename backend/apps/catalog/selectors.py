"""apps/catalog/selectors.py — the catalog's reads that the services, the API and the reports share (03 §5).

tags_of(product): the tags a product carries now, the links switched on (CAT-1). CAT-3's list and CAT-4's form read it,
and the tests that change a product send it back as it is.

price_on(unit, day): a selling unit's price on a day (CAT-2), the one rule of which row counts. A sale's server check
(SALE-2) and CAT-5's page read it; the laptops pick the same way from their copy (CAT-6).

buying_price(product, on, by): a product's buying price on a day (CAT-2), the same rule, behind cost.view. A sale's
posting copies it as the system (SALE-2), and CAT-5's page shows it to whoever holds the key.
"""

import datetime as dt

from apps.catalog.models import Price, Product, ProductCost, ProductTag, SellingUnit, Tag
from apps.catalog.permissions import require_on_every_side
from apps.core.permissions import Permission
from apps.core.tenancy import ALL_SHOPS, ShopMismatch, current_shop
from apps.people.models import StaffMember


def tags_of(product: Product) -> list[Tag]:
    """The tags `product` carries: its links switched on, never those taken off (rule 7 keeps them, switched off). In
    group order, then by name, so a form shows them the same way each time. Read inside the product's shop."""
    carried = ProductTag.objects.filter(product_id=product.pk, is_on=True).values("tag_id")
    return list(Tag.objects.filter(pk__in=carried).order_by("group", "name"))


def price_on(unit: SellingUnit, day: dt.date) -> Price | None:
    """The price of `unit` on `day`, a shop's day: the latest row that has started by then, and of two rows on one day,
    the one written last, so a typo fixed this morning reads the fix (02 §6, 03 §9). None when no price has started: a
    unit with no price is never given a guessed one. Read inside the unit's shop. The same order as get_setting's
    (apps/shops/selectors.py): the day, then when the row was written, then its id, which is time-ordered (UUIDv7), for
    two rows written in the same instant."""
    rows = Price.objects.filter(selling_unit_id=unit.pk, effective_from__lte=day)
    return rows.order_by("-effective_from", "-created_at", "-id").first()


def buying_price(product: Product, *, on: dt.date, by: StaffMember | None) -> ProductCost | None:
    """What `product` cost the shop per base unit on `on`, a shop's day: the latest row that has started, the one
    written last on its day, as price_on reads a price. None when none has started: unknown (ADR-0011), never a guess.
    `by`: who asks, with cost.view on every side the product is sold on, as its buying price is the same on each (Jack,
    CAT-1: B); PermissionDenied without it, so a seller or a loader never reads one (spec §6). None for the system, as a
    sale's posting copies it (SALE-2). Read inside the product's shop."""
    # T1: a person of another shop is a bug in the calling code, never a person's mistake, as in the services. And the
    # product's shop is the one open: read through the shop guard, another shop's product finds no row, which would
    # say "unknown" quietly, and a sale's posting would keep a line with no buying price, unseen (ADR-0022).
    if by is not None and by.shop_id != product.shop_id:
        raise ShopMismatch("buying_price was given a person of another shop.")
    open_shop = current_shop()  # raises NoShopSelected when no shop is open
    if open_shop is not ALL_SHOPS and open_shop != product.shop_id:
        raise ShopMismatch("buying_price was given a product of another shop than the one open.")
    # Who may, before any row is read.
    require_on_every_side(by, product, keys=(Permission.COST_VIEW,))
    rows = ProductCost.objects.filter(product_id=product.pk, effective_from__lte=on)
    return rows.order_by("-effective_from", "-created_at", "-id").first()
