"""apps/demo/sending.py — how the demo's two laptops send the days before today: the taps (DATA-8), the drawers'
openings (CASH-1), the past sales (DATA-9) and the record the server refuses (CTRL-4). The seed says what was tapped,
opened and sold (apps/demo/services.py); this sends it.

    Laptop ya Dawa      1 Asha's Ingia · 2 the drawer opened · 3 Meneja's Ingia · 4 sale D1-0001 · …   by time
    Laptop ya Vyakula   1 the drawer opened · 2 sale F2-0001 · 3 sale F2-0002 · …

Through the push, as a real laptop sends its outbox (SYNC-4), never by writing rows: so the demo holds nothing the
server would not have taken from a shop. Anything it refuses, or flags beyond what *Tofauti* is given to try, is a bug
in the seed, and stops the reset: its one transaction takes the wipe back too, and yesterday's demo stays.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.catalog.models import Price, SellingUnit
from apps.control.models import Flag, FlagKind
from apps.core.settings_registry import ROUNDING_STEP
from apps.demo.past_openings import PastOpening
from apps.demo.past_sales import PastSale
from apps.people.models import Device, StaffMember
from apps.sales.calculations import line_sums
from apps.shops.models import PaymentAccount, PaymentAccountKind, Shop
from apps.shops.selectors import get_setting
from apps.staffpay.models import ClockKind, NoPhoto
from apps.sync.api.serializers import MOST_DOCUMENTS
from apps.sync.models import PushedStatus
from apps.sync.push import Answer, Sent, push

# The side whose laptop everyone clocks in on, and which sends the refused record: Dawa's.
CLOCK_LAPTOP_SIDE = "D"
# The type of the record Dawa's laptop sends and the server refuses (CTRL-4): a name no card's documents will take,
# which is checked as it is sent (_send_a_refused_record).
DEMO_UNKNOWN_TYPE = "demo_unknown"


@dataclass(frozen=True)
class Record:
    # One record of a demo laptop, before it is numbered: when it was made, by the laptop's clock; its type and the
    # version of its shape; who made it; and what it says.
    at: datetime
    type: str
    schema_version: int
    made_by: StaffMember
    payload: dict[str, Any]


def send_the_records(
    shop: Shop,
    laptops: dict[str, Device],
    people: dict[str, StaffMember],
    taps: list[Record],
    openings: list[PastOpening],
    sales: list[PastSale],
    *,
    refused_of: StaffMember,
    today: date,
) -> None:
    """The days before `today`, as the demo's two laptops send them: the taps on Dawa's, and each side's openings and
    sales on its own, all in the order they were made. Then Dawa's sends the record that is refused (CTRL-4), made by
    `refused_of`. `laptops`: by the letter of their side. `people`: by the nickname a sale names its seller by, and an
    opening its opener. The caller opens the shop, and the whole of it is in the reset's one transaction."""
    for code, laptop in laptops.items():
        # Everyone clocks in on Dawa's laptop, so its records are the taps too. A laptop numbers its records in the
        # order they were made, so a later one never has an earlier time: that would say its clock moved (ATT-1's
        # sign 1). sort() keeps two taps of one minute in their order. A morning's opening is earlier than its sales,
        # so their cash joins a day already open, as at a shop (CASH-1).
        records = [
            *(taps if code == CLOCK_LAPTOP_SIDE else []),
            *_opening_records(laptop, people, [opening for opening in openings if opening.side == code]),
            *_sale_records(shop, laptop, people, [sale for sale in sales if sale.side == code], today),
        ]
        records.sort(key=lambda record: record.at)
        if code != CLOCK_LAPTOP_SIDE:
            _send_from(laptop, records)
            continue
        # One tap waits on the laptop until the others are in, so its number is missing, then late (CTRL-4): the flag
        # the server raises for it closes itself as it comes (SYNC-5). A tap, never a sale or an opening, as one that
        # comes late would be one more thing for the visitor to wonder at. Its time is later than the record before it,
        # as each record's is, so no sign says the laptop's clock moved.
        late = taps[len(taps) // 2] if taps else None
        _send_from(laptop, records, late=late)
        _send_a_refused_record(laptop, refused_of, records)
    _check_no_flag_but_those_to_try()


def _check_no_flag_but_those_to_try() -> None:
    # The push's answer names only the flags a record's own saving code raised. Those the push raises itself, for a
    # maker who held no key on the laptop's side or wasn't working then (SYNC-5), it writes and doesn't say. So the
    # shop's own flags are read: it is new, so every one is of this seed's making, and any but the two kinds the page
    # is given to try (CTRL-4) is a sale or a tap nobody here could have made. It stops the reset, as in _send_from.
    others = Flag.objects.exclude(kind__in=(FlagKind.DEVICE_GAP, FlagKind.INVALID_DOCUMENT))
    kinds = sorted(others.values_list("kind", flat=True))
    if kinds:
        raise RuntimeError(f"The push flagged the demo's records: {kinds}")


def tap_record(made_by: StaffMember, kind: ClockKind, at: datetime, *, last_heard: datetime) -> Record:
    """One tap as a clock document, version 2, made by the person's job in this shop. No photo: the demo keeps none
    (Jack, ATT-3: A). `last_heard`: when the laptop last heard from the server, before its first tap."""
    return Record(
        at=at,
        type="clock",
        schema_version=2,
        made_by=made_by,
        payload={"kind": kind, "last_server_time": last_heard.isoformat(), "no_photo": NoPhoto.DEMO},
    )


def _drawer_of(laptop: Device) -> PaymentAccount:
    # The one cash drawer of the laptop's side, as the laptop finds it (drawerOf, frontend/src/offline/drawer.ts).
    return PaymentAccount.objects.get(sides=laptop.home_side, kind=PaymentAccountKind.CASH_DRAWER)


def _opening_records(laptop: Device, people: dict[str, StaffMember], openings: list[PastOpening]) -> list[Record]:
    # Each morning one side's drawer was opened, as a drawer_opening document, version 1 (apps/money/documents.py), as
    # its laptop would send it: the drawer, and the money counted in it.
    if not openings:
        return []
    drawer = _drawer_of(laptop)
    return [
        Record(
            at=opening.at,
            type="drawer_opening",
            schema_version=1,
            made_by=people[opening.opener],
            payload={"account": str(drawer.pk), "opening_cash": str(opening.cash)},
        )
        for opening in openings
    ]


def _sale_records(
    shop: Shop, laptop: Device, people: dict[str, StaffMember], sales: list[PastSale], today: date
) -> list[Record]:
    # Each sale of one side as a sale document, version 1 (apps/sales/documents.py), as its laptop would send it: the
    # receipt's number, "D1-0001", the side's letter and the laptop's number, counted from 1 (receipts.ts); the prices
    # copied from the shop's own rows, the floor too; each line worked out with the counter's own sums (SALE-1), so the
    # server's agree; and the cash, all of it, into the side's drawer. Always at the list price (SALE-5's bargaining).
    if not sales:
        return []
    side = laptop.home_side
    drawer = _drawer_of(laptop)
    step = get_setting(ROUNDING_STEP, shop, on=today)
    units = {(unit.product.name, unit.name): unit for unit in SellingUnit.objects.select_related("product")}
    # Each kipimo's one price: the seed sets one, from today, and a visitor's come later.
    prices = {price.selling_unit_id: price for price in Price.objects.all()}
    records = []
    for number, sale in enumerate(sales, start=1):
        lines = []
        total = Decimal(0)
        for sold in sale.lines:
            unit = units[sold.product, sold.unit]
            price = prices[unit.pk]
            line_total = line_sums(sold.quantity, price.retail, price.retail, step).line_total
            total += line_total
            lines.append(
                {
                    "id": str(uuid.uuid7()),
                    "product": str(unit.product_id),
                    "selling_unit": str(unit.pk),
                    "quantity": str(sold.quantity),
                    "list_price": str(price.retail),
                    "floor_price": None if price.floor is None else str(price.floor),
                    "unit_price": str(price.retail),
                    "line_total": str(line_total),
                    "batch": None,
                }
            )
        records.append(
            Record(
                at=sale.at,
                type="sale",
                schema_version=1,
                made_by=people[sale.seller],
                payload={
                    "number": f"{side.code}{laptop.code}-{number:04}",
                    "rounding_step": str(step),
                    "total": str(total),
                    "lines": lines,
                    "cash": {"payment_id": str(uuid.uuid7()), "account": str(drawer.pk), "amount": str(total)},
                },
            )
        )
    return records


def _send_from(laptop: Device, records: list[Record], *, late: Record | None = None) -> None:
    # A laptop's records, sent through the push (SYNC-4) as it sends its outbox: numbered from 1 in the order given, in
    # pushes of at most MOST_DOCUMENTS, as the route takes (03 §6.3). Sent now, long after they were made, by a laptop
    # whose clock is right (sent_at, the server's now): so the server keeps each at the laptop's time (device_ok,
    # ATT-1). `late`: one of them, sent after all the others, with the number of its own place.
    documents = [
        Sent(
            id=uuid.uuid7(),
            type=record.type,
            schema_version=record.schema_version,
            device_seq=number,
            client_time=record.at,
            created_by=record.made_by.pk,
            payload=record.payload,
        )
        for number, record in enumerate(records, start=1)
    ]
    held_back = [sent for sent, record in zip(documents, records, strict=True) if record is late]
    in_order = [sent for sent in documents if sent not in held_back]
    batches = [in_order[start : start + MOST_DOCUMENTS] for start in range(0, len(in_order), MOST_DOCUMENTS)]
    unsent = len(documents)
    for batch in [*batches, *([held_back] if held_back else [])]:
        unsent -= len(batch)
        answers = _push_from_the_demo_laptop(laptop, batch, unsent_count=unsent)
        # The push never raises for a record it refuses: it answers invalid, and goes on (03 §6.3). Nor for one it
        # flags: that one is accepted (accept, then flag). The seed's records are its own, timed by a right clock, so
        # either is a bug in this seed, and a flag would hand a visitor a day to decide, or a sale to explain, that
        # nobody made. So it stops the reset, and its transaction takes the wipe back too: yesterday's demo stays, and
        # the deploy's smoke test shows red. The flags the answer leaves out are read once all is sent
        # (_check_no_flag_but_those_to_try).
        wrong = [
            (answer.status, answer.code, answer.fields, answer.flags)
            for answer in answers
            if answer.status != PushedStatus.ACCEPTED or answer.flags
        ]
        # Fewer answers than records: the push stopped at a server error (`retry`), and sent no more.
        if wrong or len(answers) != len(batch):
            raise RuntimeError(f"The push refused or flagged {laptop.name}'s records: {wrong}")


def _send_a_refused_record(laptop: Device, maker: StaffMember, records: list[Record]) -> None:
    # The two flags that wait on the demo's Tofauti (CTRL-4): after the laptop's last record (`records`, all it sent),
    # five minutes later, it sends one of `maker`'s of a type the server doesn't know, as a laptop whose app is newer
    # than the server's would, so it is set aside (invalid_document); and one number too far, so the number between
    # them is missing (device_gap).
    if not records:
        return
    (answer,) = _push_from_the_demo_laptop(
        laptop,
        [
            Sent(
                id=uuid.uuid7(),
                type=DEMO_UNKNOWN_TYPE,
                schema_version=1,
                device_seq=len(records) + 2,
                client_time=records[-1].at + timedelta(minutes=5),
                created_by=maker.pk,
                payload={},
            )
        ],
        unsent_count=0,
    )
    # A type a later card's documents take would be saved, or refused for its shape: not what the page is to show.
    if (answer.status, answer.code) != (PushedStatus.INVALID, "document.type_unknown"):
        raise RuntimeError(f"The push knows the demo laptop's unknown record: {answer.status} {answer.code}")


def _push_from_the_demo_laptop(laptop: Device, documents: list[Sent], *, unsent_count: int) -> list[Answer]:
    # One push of a demo laptop, by a right clock: what it sends now, sent and received at the server's now.
    now = timezone.now()
    return push(
        laptop,
        documents,
        received_at=now,
        sent_at=now,
        unsent_count=unsent_count,
        app_version=settings.APP_VERSION,
        outages=[],
    )
