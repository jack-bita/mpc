"""apps/money/documents.py — the drawer_opening document: a drawer's day opened on a shop laptop, offline too, kept by
open_drawer (CASH-1; 02 §10, 03 §5.5, §6.3).

    version 1: {"account": "<the drawer's id>", "opening_cash": "20000"}

Everything else travels on the envelope every document has (03 §6.3): who opened it, on which laptop, and when, by the
laptop's clock. The day it opens is the shop's date of that moment, as a sale's is, and its side the side of the laptop
it was typed on; for one a rescue file carried, the dying laptop's, not the loader's (made_on, SYNC-12).

The push (apps/sync/push.py) checks the envelope, the maker, their key (drawer.count, on that side) and the shape, then
calls post_drawer_opening inside its own transaction for the document; the list of document types
(apps/sync/document_types.py) names it. A broken rule is a flag, never a refusal (accept, then flag):

    Asha opens Dawa with 20,000 on one laptop; Neema opens it with 25,000 on the other, both offline
    → the first to reach the server counts, and a drawer_conflict flag about the day has both amounts and both names

What it refuses is what can't be kept at all, a bug in the laptop's code: a drawer this shop doesn't have, or that isn't
the side's own, or an amount that isn't whole shillings, 0 or more.
"""

import datetime as dt
from typing import Any, Protocol

from django.core.exceptions import ValidationError
from rest_framework import serializers

from apps.control.models import Flag, FlagKind
from apps.control.services import raise_flag
from apps.money.services import open_drawer
from apps.people.models import Device, StaffMember
from apps.shops.models import PaymentAccount


class Pushed(Protocol):
    # What the saving code reads of a pushed document; the push's Document (apps/sync/document_types.py) has each part.
    # Written here as a shape, not imported: `sync` is a layer above (ADR-0043), and hands its Document in. Its id is
    # not among them: the day's own id is the server's, as a day may be made by a sale before its opening arrives; that
    # the same opening is never kept twice is the push's answer log's to hold. Read-only, as the Document is frozen.
    @property
    def made_on(self) -> Device: ...
    @property
    def client_time(self) -> dt.datetime: ...
    @property
    def created_by(self) -> StaffMember: ...


class DrawerOpeningShape(serializers.Serializer[Any]):
    # An opening's payload, its shape's version 1: a wrong one is set aside as invalid, with the box that is wrong, and
    # nothing is kept.
    account = serializers.UUIDField()
    # Money as its column holds it (ADR-0024). An amount below 0 or with cents is open_drawer's to refuse, with the
    # drawer's own code. Never empty: a box nobody filled is not a drawer with nothing in it, which is 0, typed.
    opening_cash = serializers.DecimalField(max_digits=14, decimal_places=2)


def post_drawer_opening(document: Pushed, payload: dict[str, Any]) -> list[Flag]:
    """Open the drawer's day a laptop opened, through open_drawer. A day opened already keeps its first opening, and a
    drawer_conflict flag about it says both amounts and names both people, the first opener first."""
    # Read through the shop's guard: another shop's drawer is simply not there, as one that never was (03 §5.4).
    # Whether it is a cash drawer, and this side's, is open_drawer's to check.
    account = PaymentAccount.objects.filter(pk=payload["account"]).first()
    if account is None:
        raise ValidationError({"account": [ValidationError("No such row here.", code="does_not_exist")]})
    typed: StaffMember = document.created_by
    day, counts = open_drawer(
        # The side of the laptop it was typed on: the push checked its maker's key on this same side.
        side=document.made_on.home_side,
        account=account,
        opening_cash=payload["opening_cash"],
        opened_by=typed,
        opened_at=document.client_time,
        device=document.made_on,
    )
    first = day.opened_by
    if counts or first is None:
        # `first` is never None here, as a day opened already has its opener (the table's rule); asked for the type
        # checker.
        return []
    # Opened twice. Which amount is right, nobody here can know: two people counted, or one mistyped, or money was put
    # in between the two. So both go to the manager, and neither person closes it, as it names them both (02 §13). Said
    # even when the two amounts agree: two laptops that didn't know of each other is worth a look, and is closed in one
    # tap. In the push's transaction, so the flag and the laptop's answer are kept together.
    return [
        raise_flag(
            kind=FlagKind.DRAWER_CONFLICT,
            subject=day,
            expected=day.opening_cash,
            actual=payload["opening_cash"],
            side=day.side,
            people=[first, typed],
            by=None,
        )
    ]
