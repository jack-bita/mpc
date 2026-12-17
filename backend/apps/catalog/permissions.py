"""apps/catalog/permissions.py — who may act on a product, asked on the sides it is sold on (02 §6; Jack, CAT-1: B).

One rule, read by the services that write (apps/catalog/services.py), the selectors that read behind a key
(buying_price, apps/catalog/selectors.py) and the page that says who may (may_on_every_side, CAT-9's may_change): a key
is asked on every side a product is sold on, never on the whole shop, as a change to the product, its units or its
price reaches each of those sides' counters, and its buying price is the same on each. require_on_sides asks keys on
the sides given; require_on_every_side finds a product's sides first. Both read the person's keys once
(held_permissions, PPL-5), or take them already read (`held`), as a product's page asks several questions of one person
(CAT-11's review), and ask nothing of the system or the superuser (by=None).

A tag is the whole shop's (CAT-1), so its two rules are asked of the shop's sides, not a product's:
require_on_a_side_at_least, to add one, as a new word changes no product; require_on_every_side_of_the_shop, to change
one, as it changes how every product carrying it is found. Lebo za duka's buttons ask the same two, as a yes or no
(may_add_tags, may_change_tags, CAT-10).
"""

import uuid
from collections.abc import Callable, Iterable, Sequence

from django.core.exceptions import PermissionDenied

from apps.catalog.models import Product, ProductSide
from apps.core.permissions import HeldPermissions, Permission
from apps.core.tenancy import ShopMismatch
from apps.people.models import StaffMember
from apps.people.permissions import held_permissions
from apps.shops.models import Side


def require_on_sides(
    by: StaffMember | None, sides: Iterable[Side], *, keys: Sequence[Permission], held: HeldPermissions | None = None
) -> None:
    # Each of `keys` on each of `sides`, named by every caller: no key is asked by default, so a new caller that forgot
    # to say which key would fail at once, never let product.manage holders through to a price or a buying price
    # (CAT-2's review). From one read of the person's keys (held_permissions, two queries), not one per side as
    # require() would: a shop with five sides costs what one with two does. The same two checks require() makes,
    # through the one calculation of what a person holds on a side (HeldPermissions.on, PPL-5): T1 first, a side of
    # another shop being a bug in the calling code, then the keys. Nothing asked of the system or the superuser.
    if by is None:
        return
    # The keys a caller read already are `by`'s own, read the same way: the page's, for its several questions.
    if held is None:
        held = held_permissions(by)
    for side in sides:
        if side.shop_id != by.shop_id:
            raise ShopMismatch("The side belongs to another shop than the person.")
        for key in keys:
            if key not in held.on(side.pk):
                # English for the logs; the screens translate the code (ADR-0032), as require's own refusal.
                raise PermissionDenied(f"This person may not {key} here.")


def require_on_every_side(
    by: StaffMember | None, product: Product, *, keys: Sequence[Permission], held: HeldPermissions | None = None
) -> None:
    # Jack's B (02 §6): each of `keys` on every side the product is sold on, named by every caller: product.manage for
    # the product and its units, price.change for a price, cost.view (and price.change) for a buying price (CAT-2). A
    # service that writes holds the product's lock, so no side is put on or taken off while it asks; a read
    # (buying_price) takes the sides as they are at that moment.
    if by is None:
        return
    sides = list(
        Side.objects.filter(
            pk__in=ProductSide.objects.filter(product_id=product.pk, sold_here=True).values("side_id")
        ).order_by("pk")
    )
    # The services keep a product sold on one side at least (add_product, change_product_side), but a row switched off
    # by hand or by an import would leave none, and "every side of none" asks nobody's key: an open door. Refused
    # instead, whoever asks, as the tenancy guard fails closed (ADR-0022). The way back is a side's own row switched
    # on, which asks the key on that side alone. English for the logs; the screens show permission_denied's words.
    if not sides:
        raise PermissionDenied("The product is sold on no side, so no key can be asked. Switch a side on first.")
    require_on_sides(by, sides, keys=keys, held=held)


def may_on_every_side(
    by: StaffMember | None, product: Product, *, keys: Sequence[Permission], held: HeldPermissions | None = None
) -> bool:
    # The same rule as require_on_every_side, as a yes or no, for a page that shows a button only to whoever its action
    # would let through (CAT-9's may_change): asked through the one rule, never a copy of it, so the button and the
    # refusal can never disagree. A product on no side is a no, as it is refused.
    try:
        require_on_every_side(by, product, keys=keys, held=held)
    except PermissionDenied:
        return False
    return True


def require_on_a_side_at_least(
    by: StaffMember | None, *, keys: Sequence[Permission], held: HeldPermissions | None = None
) -> None:
    # Each of `keys` on one side at least, each asked on its own: adding a tag, which changes no product until one
    # carries it, so an Order writer on Vyakula alone may (CAT-1). Not "all on the same side": a person with one key on
    # Dawa and another on Vyakula passes. Today every caller asks product.manage alone, so it makes no difference; a
    # caller that needs two keys together on one side asks require_on_sides instead (CAT-10's review). A person
    # suspended, or gone, holds it nowhere (X2).
    if by is None:
        return
    if held is None:
        held = held_permissions(by)
    for key in keys:
        held_on = held.sides_with(key)
        if held_on is not None and not held_on:
            # English for the logs; the screens translate the code (ADR-0032), as require's own refusal.
            raise PermissionDenied(f"This person may not {key} on any side.")


def require_on_every_side_of_the_shop(
    by: StaffMember | None, shop_id: uuid.UUID, *, keys: Sequence[Permission], held: HeldPermissions | None = None
) -> None:
    # Each of `keys` on each side of the shop, switched-off ones too (CAT-1's note), side by side, as a product on every
    # side asks: someone given the key on Dawa and on Vyakula, each by a role of its own, holds it on both. Changing a
    # tag. Filtered by the shop, never read whole: a nightly job or a command opens every shop (system_context()), where
    # a plain read would bring shop B's sides too, and asking for a key there is refused as a bug (ShopMismatch).
    if by is None:
        return
    sides = list(Side.objects.filter(shop_id=shop_id).order_by("pk"))
    # A shop with no side yet: "every side of none" would ask nobody's key, an open door, so refused, whoever asks, as
    # a product sold on no side is (require_on_every_side, ADR-0022: fail closed). The system sets a shop up (by=None).
    # English for the logs; the screens show permission_denied's words.
    if not sides:
        raise PermissionDenied("The shop has no side, so no key can be asked.")
    require_on_sides(by, sides, keys=keys, held=held)


def may_add_tags(by: StaffMember | None, *, held: HeldPermissions | None = None) -> bool:
    # Lebo za duka's + Ongeza lebo (CAT-10): add_tag's own rule as a yes or no, never a copy of it.
    return _may(lambda: require_on_a_side_at_least(by, keys=(Permission.PRODUCT_MANAGE,), held=held))


def may_change_tags(by: StaffMember | None, shop_id: uuid.UUID, *, held: HeldPermissions | None = None) -> bool:
    # Each lebo's Badilisha (CAT-10): change_tag's own rule as a yes or no. The same for every tag of the shop, as each
    # is the whole shop's, so one answer for the page, not one per row.
    return _may(lambda: require_on_every_side_of_the_shop(by, shop_id, keys=(Permission.PRODUCT_MANAGE,), held=held))


def _may(ask: Callable[[], None]) -> bool:
    try:
        ask()
    except PermissionDenied:
        return False
    return True
