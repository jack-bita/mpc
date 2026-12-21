"""apps/sales/documents.py — the sale document: a cash sale a shop laptop pushes, kept whole by post_sale (SALE-15; 02
§9, 03 §5.5, §6.3).

    version 1: {"number": "V1-0012", "rounding_step": "1", "total": "61459",
                "lines": [{"id": ..., "product": ..., "selling_unit": ..., "quantity": "1", "list_price": "65000",
                           "floor_price": "60000", "unit_price": "61000", "line_total": "61000", "batch": null}, ...],
                "cash": {"payment_id": ..., "account": ..., "amount": "61459"}}

The push (apps/sync/push.py) checks the envelope, the maker, their keys (sale.write and sale.take_payment, on the side
of the laptop that made it) and the shape, then calls post_sale_document inside its own transaction for the document;
the list of document types (apps/sync/document_types.py) names it. As every saving code does (tests/probe/documents.py):
it saves inside a recording_changes block, which joins the push's; with the laptop's ids, so an id another shop holds
clashes and is never overwritten; and a broken rule is a flag, never a refusal (accept, then flag). What it refuses is
what can't be kept at all, a bug in the laptop's code: a row of no product this shop has, lines that don't add up to
the laptop's own total, and post_sale's refusals.

What only the server can check, as the laptop's copy of the catalog may be old (02 §17), is flagged about the sale, one
flag of each kind however many lines broke it, on its side, naming its seller:

    a product or a selling unit archived, or a product not sold on the sale's side    → not_for_sale
    a line below its floor, with no approval (none travels in a sale before SALE-6)  → below_floor (M5)

"Archived" is the product's status as the sale arrives, not as it was sold (Claude's default, SALE-15's card): a sale
made before Baba archived the feed and pushed after is flagged too, and a manager dismisses it.

The money is kept as the laptop agreed it with the customer (03 §5.5, Jack: B): each line's total as sent. The server
works the sums out again with SALE-1's functions, and where its total differs, a total_mismatch flag says both:

    Vyakula laptop: 61,460, paid 61,460    server: 61,459    → kept at 61,460; flag, expected 61,459, actual 61,460

A sale names no side: it is the side of the laptop that made it, its cash in that side's drawer and its goods off that
side's shelf. For a sale a rescue file carried, the dying laptop's side, not the loader's (made_on, SYNC-12).
"""

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Context, Decimal, localcontext
from typing import Any, Protocol

from django.core.exceptions import ValidationError
from django.db.models import Model
from rest_framework import serializers

from apps.catalog.models import Product, ProductSide, ProductStatus, SellingUnit, SellingUnitStatus
from apps.control.models import Flag, FlagKind
from apps.control.services import raise_flag
from apps.inventory.models import Batch
from apps.people.models import Device, StaffMember
from apps.sales.calculations import PriceCheck, line_sums, price_check, sale_totals
from apps.sales.models import Sale
from apps.sales.services import CashTaken, FromTheCounter, NewLine, post_sale
from apps.shops.models import PaymentAccount

# Enough digits for any sum of a sale's money, whatever the caller's thread has set: the same 40 as SALE-1's sums.
_EXACT = Context(prec=40)


class Pushed(Protocol):
    # What the saving code reads of a pushed document; the push's Document (apps/sync/document_types.py) has each
    # part. Written here as a shape, not imported: `sync` is the layer above (ADR-0043), and hands its Document in.
    # The type checker proves it fits where the list of types names post_sale_document. Read-only, as the Document is
    # frozen.
    @property
    def id(self) -> uuid.UUID: ...
    @property
    def device(self) -> Device: ...
    @property
    def made_on(self) -> Device: ...
    @property
    def device_seq(self) -> int: ...
    @property
    def client_time(self) -> dt.datetime: ...
    @property
    def received_at(self) -> dt.datetime: ...
    @property
    def created_by(self) -> StaffMember: ...


# Money with two places and quantities with three, as their columns hold them (ADR-0024): anything else is a wrong
# shape, beside its box. Within those, post_sale says what isn't a sale's (cents on a price, 0.35 of a bag) with its own
# codes, so the counter's warning names the rule, not the column.
def _money(**options: Any) -> serializers.DecimalField:
    return serializers.DecimalField(max_digits=14, decimal_places=2, **options)


class SaleLineShape(serializers.Serializer[Any]):
    # One line as the laptop sold it. Its ids are the laptop's own (03 §6.2): the line's, so a return made on the laptop
    # can name it; the product's, the unit's and the lot's, read here inside the shop the laptop's key opened.
    id = serializers.UUIDField()
    product = serializers.UUIDField()
    selling_unit = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    # The three prices it copied from its own price list (02 §9): the floor empty when the product may not be bargained.
    list_price = _money()
    floor_price = _money(allow_null=True)
    unit_price = _money()
    # What the line came to on the laptop, the money the customer agreed (Jack, SALE-15: B).
    line_total = _money()
    # The lot it took from, for a drug (S3); none for a product without lots.
    batch = serializers.UUIDField(allow_null=True)


class CashShape(serializers.Serializer[Any]):
    # The cash the customer handed over: the payment's id, as the laptop made it, the drawer it went into, how much.
    payment_id = serializers.UUIDField()
    account = serializers.UUIDField()
    amount = _money()


class SaleShape(serializers.Serializer[Any]):
    # A sale's payload, its shape's version 1: a wrong one is set aside as invalid, with the box that is wrong, and
    # nothing is kept. The receipt's number may come blank or long here: post_sale refuses both with a sale's own code.
    number = serializers.CharField(allow_blank=True, trim_whitespace=False)
    # The shop's rounding step the laptop worked the sale out with, copied onto it (T4).
    rounding_step = _money()
    # Empty is post_sale's to refuse (sale.no_lines), with its own code.
    lines = SaleLineShape(many=True, allow_empty=True)
    # The sale's total on the laptop: its lines' totals added up, or the laptop's code is wrong.
    total = _money()
    cash = CashShape()


def _rows[Row: Model](model: type[Row], ids: Sequence[uuid.UUID | None]) -> dict[uuid.UUID, Row]:
    # The rows the payload names, of the shop the push opened, read in one query, through the shop's guard: a product of
    # another shop is simply not there, as one that never was (03 §5.4), so the answer tells nothing of other shops.
    wanted = {row_id for row_id in ids if row_id is not None}
    return {row.pk: row for row in model._default_manager.filter(pk__in=wanted)}


def _rows_named(payload: dict[str, Any]) -> tuple[list[NewLine], PaymentAccount]:
    # Each line with its rows, and the drawer the cash went into: every id this shop doesn't hold named at once, beside
    # its box, with DRF's own code for a row that isn't there (does_not_exist), so the counter's warning names every
    # mistake together (ADR-0040), a line's product and the cash's drawer alike (the review). Whether the drawer is this
    # side's, and a drawer at all, is take_cash_payment's to check (MONEY-1).
    lines: list[dict[str, Any]] = payload["lines"]
    products = _rows(Product, [line["product"] for line in lines])
    units = _rows(SellingUnit, [line["selling_unit"] for line in lines])
    batches = _rows(Batch, [line["batch"] for line in lines])
    account = PaymentAccount.objects.filter(pk=payload["cash"]["account"]).first()
    missing: dict[str, list[ValidationError]] = {}
    for index, line in enumerate(lines):
        for box, found in (("product", products), ("selling_unit", units), ("batch", batches)):
            if line[box] is not None and line[box] not in found:
                missing[f"lines.{index}.{box}"] = [ValidationError("No such row here.", code="does_not_exist")]
    if account is None:
        missing["cash.account"] = [ValidationError("No such row here.", code="does_not_exist")]
    # A missing drawer is in `missing` already; named here too, so the type checker knows it is found below.
    if missing or account is None:
        raise ValidationError(missing)
    new_lines = [
        NewLine(
            line_id=line["id"],
            product=products[line["product"]],
            selling_unit=units[line["selling_unit"]],
            quantity=line["quantity"],
            list_price=line["list_price"],
            floor_price=line["floor_price"],
            unit_price=line["unit_price"],
            line_total=line["line_total"],
            batch=None if line["batch"] is None else batches[line["batch"]],
        )
        for line in lines
    ]
    return new_lines, account


def post_sale_document(document: Pushed, payload: dict[str, Any]) -> list[Flag]:
    """Keep a cash sale a laptop pushed, through post_sale, at the laptop's numbers, and flag what only the server can
    check: its own sums differing, an archived product or unit, a product off the side, a price below the floor. The
    sale is its maker's: who sold it, took the money and handed it over (X3)."""
    # The side of the laptop that made it: for a rescued sale, the dying laptop's, not the loader's (SYNC-12). The push
    # checked its maker's keys on this same side.
    side = document.made_on.home_side
    lines, account = _rows_named(payload)
    # The laptop's own total, its lines added up: a laptop that says otherwise has a bug, and which of its numbers the
    # customer paid can't be told. Refused, beside the total, before anything is written. After the rows above, so a
    # missing product or drawer is named first; the agreed totals are whole money by their shape, so the sum is exact.
    # With 40 digits, whatever the thread has set, as every sum of a sale is (SALE-1): at 5, 1,369,690 would be
    # 1,369,700, and a right sale refused (the review).
    with localcontext(_EXACT):
        laptops_total = sum((line.line_total for line in lines), Decimal(0))
    if payload["total"] != laptops_total:
        raise ValidationError(
            {"total": [ValidationError("The lines don't add up to the total.", code="sale.total_not_lines")]}
        )
    sale = post_sale(
        sale_id=document.id,
        side=side,
        number=payload["number"],
        # The laptop whose key sent it, its number there and its clock, as a clock-in keeps them (CounterRecord).
        counter=FromTheCounter(
            device=document.device,
            device_seq=document.device_seq,
            client_time=document.client_time,
            received_at=document.received_at,
        ),
        lines=lines,
        step=payload["rounding_step"],
        cash=CashTaken(payment_id=payload["cash"]["payment_id"], account=account, amount=payload["cash"]["amount"]),
        # When the money changed hands, by the laptop's clock: the push checks the maker's keys by the same moment. A
        # sale has no time check of its own, as a clock-in has (Claude's default, SALE-15's card).
        occurred_at=document.client_time,
        by=document.created_by,
    )
    seller = document.created_by
    broken = _total_mismatch(sale, lines, payload["rounding_step"]) + _catalog_breaks(sale, lines)
    # Each about the sale, on its side, naming its seller, who may say what happened at the counter. After post_sale,
    # in the push's transaction: a sale refused leaves no flag.
    return [
        raise_flag(kind=kind, subject=sale, expected=expected, actual=actual, side=sale.side, people=[seller], by=None)
        for kind, expected, actual in broken
    ]


# A rule a kept sale broke: its flag's kind, and what was expected and what is, for a kind that has numbers.
_Broken = tuple[FlagKind, Decimal | None, Decimal | None]


def _total_mismatch(sale: Sale, lines: Sequence[NewLine], step: Decimal) -> list[_Broken]:
    # The server's own sums, by the same functions the laptop uses (SALE-1), from the prices the laptop copied and the
    # step it worked with: the two agree unless one side's code is wrong. After post_sale, so every input is one it
    # took. Where they differ, the sale stays at the laptop's numbers, the money that changed hands (03 §5.5), and the
    # flag says both: the server's total expected, the laptop's as it is. Only the totals are compared, as the card
    # asks: two lines off by +1 and −1 come to the same money, which is what the customer paid, and raise no flag.
    servers = sale_totals(
        [line_sums(line.quantity, line.list_price, line.unit_price, step) for line in lines], Decimal(0)
    ).total
    return [] if servers == sale.total else [(FlagKind.TOTAL_MISMATCH, servers, sale.total)]


def _catalog_breaks(sale: Sale, lines: Sequence[NewLine]) -> list[_Broken]:
    # The catalog as the server holds it now, which the laptop's copy may not have caught up with. The rows were read
    # for the sale already (_rows_named); the sides in one more query, through the shop's guard.
    sold_here = set(
        ProductSide.objects.filter(
            side=sale.side, sold_here=True, product__in=[line.product for line in lines]
        ).values_list("product_id", flat=True)
    )
    broken: list[_Broken] = []
    if any(
        line.product.status == ProductStatus.ARCHIVED
        or line.selling_unit.status == SellingUnitStatus.ARCHIVED
        or line.product.pk not in sold_here
        for line in lines
    ):
        broken.append((FlagKind.NOT_FOR_SALE, None, None))
    # By the prices the laptop copied, as the sale keeps them: with no floor, the list price is the floor (02 §9). The
    # floor is never above the list here, as post_sale refused that (sale.price_invalid).
    if any(price_check(line.list_price, line.floor_price, line.unit_price) == PriceCheck.BELOW_FLOOR for line in lines):
        broken.append((FlagKind.BELOW_FLOOR, None, None))
    return broken
