"""apps/sync/tests/test_drawer_rows.py — which drawers' days a shop's laptops hold, and how one opened on a laptop
reaches the others (CASH-1; 03 §6.1, §6.4).

Dawa has two laptops. At 07:12 Asha counts 20,000 in its drawer and opens it on the first. The second must learn of it
at its next sync, or Neema, who sells there, would be asked to open the same drawer again:

    list             a laptop gets                                    not sent
    drawer_session   every drawer's day somebody opened, with how     a day a payment made, which nobody has opened: the
                     much, who and when, while it is still open       laptop reads it as not opened, and asks for it

A day of yesterday nobody counted stays on the list beside today's. First what the list holds, then what a pull brings:
the opening arrives through the push, as the laptop sends it (apps/money/documents.py).

Fake data only: the repo is public (03 §10).
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.renderers import JSONRenderer

from apps.core.permissions import RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.money.models import DrawerSession
from apps.money.services import open_drawer, take_cash_payment
from apps.people.models import Device, StaffMember
from apps.sales.tests.helpers import drawer_of
from apps.shops.models import Shop, Side
from apps.sync import pull
from apps.sync.api.serializers import DrawerSessionRecord
from apps.sync.push import Answer, Sent, push
from apps.sync.selectors import drawer_session_rows
from tests.change_log import last_line, lines_written

pytestmark = pytest.mark.django_db

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]

# Fake data only (rule 10): a made-up morning in Arusha (UTC+3).
MORNING_CASH = Decimal("20000")
AT_07_12 = dt.datetime(2026, 12, 19, 4, 12, tzinfo=dt.UTC)
AT_07_20 = dt.datetime(2026, 12, 19, 4, 20, tzinfo=dt.UTC)
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)
RECEIVED_AT = dt.datetime(2026, 12, 19, 8, 0, tzinfo=dt.UTC)
ONE_DAY = dt.timedelta(days=1)


def opened(side: Side, staff: StaffMember, laptop: Device, *, at: dt.datetime = AT_07_12) -> DrawerSession:
    # The side's drawer opened with 20,000, through the service, inside the side's shop as a visit is.
    with shop_context(side.shop_id):
        day, _ = open_drawer(
            side=side, account=drawer_of(side), opening_cash=MORNING_CASH, opened_by=staff, opened_at=at, device=laptop
        )
    return day


def paid(side: Side, staff: StaffMember) -> None:
    # 12,000 in cash into the side's drawer at 10:14: on a day nobody opened, it makes the day.
    with shop_context(side.shop_id):
        take_cash_payment(
            payment_id=uuid.uuid7(),
            side=side,
            account=drawer_of(side),
            amount=Decimal("12000"),
            received_by=staff,
            received_at=AT_10_14,
            by=staff,
        )


def sent(shop: Shop) -> list[dict[str, Any]]:
    # The list as a laptop of `shop` gets it, as JSON, which is all a laptop ever sees.
    with shop_context(shop):
        data = DrawerSessionRecord(drawer_session_rows(shop), many=True).data
    rows: list[dict[str, Any]] = json.loads(JSONRenderer().render(data))
    return rows


def pulled(shop: Shop, cursor: int) -> list[dict[str, Any]]:
    # What a laptop of `shop` at `cursor` learns at its next pull, as JSON.
    with shop_context(shop):
        answer = pull.page(shop, cursor)
    page: dict[str, Any] = json.loads(JSONRenderer().render(answer))
    changes: list[dict[str, Any]] = page["changes"]
    return changes


def pushed(laptop: Device, maker: StaffMember, *, amount: str = "20000", at: dt.datetime = AT_07_12) -> Answer:
    # An opening of Dawa's drawer typed on `laptop`, pushed as the route runs it.
    document = Sent(
        id=uuid.uuid7(),
        type="drawer_opening",
        schema_version=1,
        device_seq=1,
        client_time=at,
        created_by=maker.pk,
        payload={"account": str(drawer_of(laptop.home_side).pk), "opening_cash": amount},
        carried_from=None,
    )
    with shop_context(laptop.shop_id):
        [answer] = push(
            laptop,
            [document],
            received_at=RECEIVED_AT,
            sent_at=RECEIVED_AT,
            unsent_count=0,
            app_version="2026.12.1",
            outages=[],
        )
    return answer


@pytest.fixture
def asha(staff_a: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # A seller on Dawa, who may count its drawer, so may open it (drawer.count).
    give_role(staff_a, RoleTemplate.SELLER, side_a)
    return staff_a


@pytest.fixture
def neema(staff_a2: StaffMember, side_a: Side, give_role: GiveRole) -> StaffMember:
    # Another seller on Dawa, at the side's second laptop.
    give_role(staff_a2, RoleTemplate.SELLER, side_a)
    return staff_a2


@pytest.fixture
def second_laptop(shop_a: Shop, side_a: Side) -> Device:
    with shop_context(shop_a):
        return Device.objects.create(shop=shop_a, home_side=side_a, name="Laptop ya Dawa 2", code=2, key_hash="d" * 64)


# --- what the list holds ----------------------------------------------------------------------------------------------


def test_an_open_day_is_sent_with_its_opening(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device
) -> None:
    # What *Droo* says on any laptop of the side: when, who and how much, money as a string (ADR-0024). Nothing of what
    # came in since: how much should be in the drawer now is never said before the count (M7).
    day = opened(side_a, staff_a, device_a)
    assert sent(shop_a) == [
        {
            "id": str(day.pk),
            "account": str(drawer_of(side_a).pk),
            "business_date": "2026-12-19",
            "opening_cash": "20000.00",
            "opened_by": str(staff_a.pk),
            "opened_at": "2026-12-19T04:12:00Z",
        }
    ]


def test_yesterdays_day_not_counted_is_sent_beside_todays(
    shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device
) -> None:
    # Nobody counted yesterday's drawer: its day is still open, so it stays on the list, whatever today is. The laptop
    # asks for one day by its date, so yesterday's is never taken for today's.
    yesterday = opened(side_a, staff_a, device_a, at=AT_07_12 - ONE_DAY)
    today = opened(side_a, staff_a, device_a)
    assert [(row["id"], row["business_date"]) for row in sent(shop_a)] == [
        (str(yesterday.pk), "2026-12-18"),
        (str(today.pk), "2026-12-19"),
    ]


def test_a_day_nobody_opened_is_not_sent(shop_a: Shop, side_a: Side, staff_a: StaffMember, device_a: Device) -> None:
    # Cash that came before the opening made the day. No laptop may read it as opened: Asha's 20,000 would never be
    # asked for. Once she opens it, the same day is sent.
    paid(side_a, staff_a)
    assert sent(shop_a) == []
    day = opened(side_a, staff_a, device_a)
    assert [row["id"] for row in sent(shop_a)] == [str(day.pk)]


def test_each_shop_gets_its_own_days(
    shop_a: Shop,
    side_a: Side,
    staff_a: StaffMember,
    device_a: Device,
    shop_b: Shop,
    side_b: Side,
    staff_b: StaffMember,
) -> None:
    # T1: shop A's laptops never learn that shop B's drawer is open, nor with how much.
    with shop_context(shop_b):
        device_b = Device.objects.create(shop=shop_b, home_side=side_b, name="Laptop", code=1, key_hash="b" * 64)
    a_day = opened(side_a, staff_a, device_a)
    b_day = opened(side_b, staff_b, device_b)
    assert [row["id"] for row in sent(shop_a)] == [str(a_day.pk)]
    assert [row["id"] for row in sent(shop_b)] == [str(b_day.pk)]
    with shop_context(shop_b), pytest.raises(ShopMismatch):
        drawer_session_rows(shop_a)


# --- what a pull brings -----------------------------------------------------------------------------------------------


def test_opened_on_one_laptop_open_on_the_other(shop_a: Shop, device_a: Device, asha: StaffMember) -> None:
    # Done when: Asha's opening, once pushed, comes to every laptop that pulls after it, Asha's own too, as one line
    # with the day whole. Its number is the answer's posted_seq, so her laptop knows when the server's copy has it.
    start = last_line(shop_a)
    answer = pushed(device_a, asha)
    [change] = pulled(shop_a, start)
    [day] = sent(shop_a)
    assert (change["entity"], change["op"], change["data"]) == ("drawer_session", "upsert", day)
    assert (answer.status, answer.posted_seq) == ("accepted", change["seq"])


def test_an_opening_that_fills_a_day_comes_too(
    shop_a: Shop, side_a: Side, device_a: Device, asha: StaffMember, neema: StaffMember
) -> None:
    # Neema's sale made the day on the server first. It writes no line, as no laptop is sent a day nobody opened; the
    # opening that fills it does.
    with lines_written(shop_a) as before:
        paid(side_a, neema)
    assert before == []
    start = last_line(shop_a)
    pushed(device_a, asha)
    [change] = pulled(shop_a, start)
    assert (change["entity"], change["op"], change["data"]["opened_by"]) == ("drawer_session", "upsert", str(asha.pk))


def test_a_second_opening_brings_nothing_new(
    shop_a: Shop, device_a: Device, second_laptop: Device, asha: StaffMember, neema: StaffMember
) -> None:
    # Both offline, both opened it. Neema's arrives second and changes nothing, so it writes no line; her laptop's next
    # pull brings the day as Asha opened it, which is the one that counts.
    start = last_line(shop_a)
    pushed(device_a, asha)
    with lines_written(shop_a) as second:
        answer = pushed(second_laptop, neema, amount="25000", at=AT_07_20)
    assert (answer.status, answer.posted_seq, second) == ("accepted", None, [])
    [change] = pulled(shop_a, start)
    assert (change["data"]["opening_cash"], change["data"]["opened_by"]) == ("20000.00", str(asha.pk))
