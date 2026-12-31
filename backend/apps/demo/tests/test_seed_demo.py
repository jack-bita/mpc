"""apps/demo/tests/test_seed_demo.py — the demo seed: the same shop every time, and never on data that isn't the demo's
(DATA-1, ADR-0029).

The seed wipes the whole database before it makes the demo shop (apps/demo/services.py says why), so most of these
tests prove what it refuses, and that a refusal writes nothing:

    no DEMO_SEED=yes          → refused (demo.no_sign): the real server never has the sign
    a shop that isn't a demo  → refused (demo.other_shop): a live shop's data is real, beside the demo's too
    today's demo shop         → kept: a visitor back from a break finds their work
    an earlier day's          → made again, the day being Arusha's, not UTC's

And the days before today, from the 1st of last month (DATA-8, DATA-2): Asha, Baraka and Meneja tapping Ingia and Toka
on Laptop ya Dawa, so the month page (ATT-5) has days to show, and a whole month gone by waits for its pay to be
approved (WAGE-3). Those tests work the days out through the book (ATT-10) and count them, or approve the month. Only
the tests that take `three_weeks` or `from_last_month` get them; the others make the shop with no day before today, as
the taps cost the seed some seconds (conftest.py). A test about one day of the month stops the clock there, so it means
the same on any day it runs.

And what the shop sold on those days (DATA-9): only the tests that take `with_past_sales`, beside a span of days, get
the sales, which cost the seed more than the taps do. Their rules are proven with no database, for years of mornings
(test_past_sales.py); here, that the shop holds those very sales, on Mauzo and on its shelves. And the morning each
drawer was opened before them (CASH-1), whose rules are proven the same way (test_past_openings.py).

The logins are written here as the visitors read them (README, docs/runbooks/demo.md, 04's notes, the browser test),
never imported from the seed: a changed PIN must turn a test red, not pass quietly while the README says another.

`fresh_content_types` clears Django's memory of content types after each test: the seed's flush makes them again
with new ids, and the test's rollback takes those back, so the next test must not find them in memory.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from typing import Any
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError, connection
from django.db.models import Sum
from django.test import Client
from django.utils import timezone
from pytest_django import Settings

from apps.catalog.models import Price, Product, ProductSide, ProductTag, SellingUnit, Tag
from apps.catalog.selectors import products_found
from apps.control.models import AttachmentKind, Flag, FlagKind, FlagNote, FlagStatus
from apps.control.services import resolve_flag
from apps.core.models import ChangeOp, SequenceName
from apps.core.permissions import Permission
from apps.core.sequences import next_numbers
from apps.core.settings_registry import ATTENDANCE_ON, CLOSING, LATE_FINE, SECOND_FINE
from apps.core.tenancy import shop_context
from apps.demo import goods, products, sending, services
from apps.demo.past_sales import PastSale, SoldLine
from apps.demo.products import DemoProduct
from apps.demo.services import (
    SHOP_CODE,
    PublicHoliday,
    Seeded,
    coming_public_holidays,
    register_demo_device,
    seed_demo,
)
from apps.inventory.models import Batch, MovementType, StockBalance, StockMovement
from apps.money.models import DrawerSession, Payment, PaymentMethod
from apps.people.models import Device, PermissionGrant, RoleAssignment, StaffMember, User
from apps.people.permissions import effective_permissions
from apps.people.pins import pin_matches
from apps.people.services import add_worker, end_permission, mark_left, suspend
from apps.sales.models import Sale, SaleLine
from apps.sales.selectors import RowsBy, last_receipt_number, sales_totals
from apps.shops.models import Closure, ClosureStatus, PaymentAccountKind, Setting, Shop, ShopKind, Side
from apps.shops.selectors import get_setting, shop_day, shop_today
from apps.shops.services import NewSide, create_shop
from apps.staffpay.calculations import PaidAs
from apps.staffpay.models import (
    Advance,
    AttendanceEvent,
    DayChoice,
    DayStatus,
    MealMoney,
    NoPhoto,
    PayRate,
    PayRun,
    Payslip,
    ReviewReason,
    TimeCheck,
)
from apps.staffpay.services import (
    advances_month,
    approve_month,
    attendance_month,
    decide_day,
    meal_money_days,
    pay_month,
    record_advance,
    record_meal_money,
    set_pay_rate,
    void_advance,
    void_meal_money,
    work_out_days,
)
from apps.sync.models import PushedDocument, PushedStatus
from apps.sync.push import Answer, Sent, push
from apps.sync.registry import REGISTRY
from tests.change_log import lines_after

pytestmark = pytest.mark.django_db

# The demo's public logins, as visitors read them. Change them here only together with every place that prints them.
MANAGER_EMAIL = "meneja@example.com"
MANAGER_PASSWORD = "jaribu-demo"
PINS = {"Asha": "2580", "Baraka": "1470"}


@pytest.fixture(autouse=True)
def demo_sign(settings: Settings) -> None:
    # Every test here runs where the sign is set, as on the demo; the one that proves the refusal takes it away.
    settings.DEMO_SEED = True


@pytest.fixture(autouse=True)
def fresh_content_types() -> Iterator[None]:
    yield
    ContentType.objects.clear_cache()


def the_demo_shop() -> Shop:
    return Shop.objects.get(kind=ShopKind.DEMO, code=SHOP_CODE)


def first_of_last_month(today: date) -> date:
    # The demo's first day (DATA-2), worked out here another way than the seed's: a month back, or a year back in
    # January.
    return date(today.year, today.month - 1, 1) if today.month > 1 else date(today.year - 1, 12, 1)


def working_days_from(first: date, today: date) -> int:
    # How many working days from `first` to the day before `today`: every day but Sunday, as the demo closes on no day
    # gone by (a closure starts today or later).
    return sum(1 for n in range((today - first).days) if (first + timedelta(days=n)).weekday() != 6)


def stop_the_clock(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    # Every "now" the seed, the book and the approval read (shop_today, the push's times), at one moment.
    monkeypatch.setattr(timezone, "now", lambda: moment)


def approve_as_read(shop: Shop, month: date, by: StaffMember) -> Any:
    # A month's pay read as Mishahara shows it, then approved as it was read (WAGE-3), as a visitor's tap does.
    seen = {line.staff_id: line.total for line in pay_month(shop, month).workers}
    return approve_month(shop, month, run_id=uuid.uuid7(), seen=seen, by=by)


def what_the_shop_holds() -> dict[str, Any]:
    # Everything a visitor meets, with nothing that changes from one build to the next: no ids, no times, no hashes.
    # Whether each PIN and the password work is checked against the public logins instead, as a visitor would.
    shop = the_demo_shop()
    with shop_context(shop):
        side_list = sorted(Side.objects.values_list("code", "name"))
        sides = {side.pk: side.code for side in Side.objects.all()}
        staff = list(StaffMember.objects.order_by("display_name"))
        users = {user.pk: user for user in User.objects.filter(pk__in=[member.user_id for member in staff])}
        people = []
        for member in staff:
            user = users[member.user_id]
            roles = sorted(
                (assignment.role.template, "every side" if assignment.side_id is None else sides[assignment.side_id])
                for assignment in RoleAssignment.objects.filter(staff=member).select_related("role")
            )
            # Keys given beyond a role (grant_permission), as the roles are read: code and side.
            keys = sorted(
                (grant.permission, "every side" if grant.side_id is None else sides[grant.side_id])
                for grant in PermissionGrant.objects.filter(staff=member)
            )
            # Their daily rates (WAGE-1): the amount, whether they share the meals, and that each starts on their
            # first day, set by the system.
            rates = [
                (str(rate.daily_rate), rate.shares_meals, rate.effective_from == member.started_on, rate.created_by_id)
                for rate in PayRate.objects.filter(staff=member)
            ]
            pin = PINS.get(member.display_name)
            people.append(
                {
                    "name": (user.full_name, member.display_name),
                    "email": user.email,
                    "staff": user.is_staff,
                    "roles": roles,
                    "keys": keys,
                    "rates": rates,
                    "pin works": pin is not None and pin_matches(pin, member.pin_hash, staff_id=member.pk),
                    "password works": user.check_password(MANAGER_PASSWORD),
                }
            )
        # Every tap (DATA-8): who, in or out, and when by the laptop's clock. Two builds on one day make the same, as
        # the minutes come from a fixed seed.
        taps = sorted(
            (event.staff.display_name, event.kind, event.client_time)
            for event in AttendanceEvent.objects.select_related("staff")
        )
        # The meal money (WAGE-7): which days, how much, and who typed it.
        meals = sorted(MealMoney.objects.values_list("date", "amount", "created_by__display_name"))
        # The money given before payday (WAGE-8): to whom, when, how much, and who typed it.
        advances = sorted(
            Advance.objects.values_list("staff__display_name", "date", "amount", "created_by__display_name", "note")
        )
        # What it sells (CAT-3): each product with the letters of its sides, and each unit with its size and prices.
        on_sides = list(ProductSide.objects.values_list("product__name", "side__code"))
        sides_of = {
            product: sorted(code for item, code in on_sides if item == product)
            for product in Product.objects.values_list("name", flat=True)
        }
        sells = sorted(
            (
                name,
                tuple(sides_of[name]),
                tuple(
                    sorted(SellingUnit.objects.filter(product__name=name).values_list("name", "factor", "is_default"))
                ),
            )
            for name in sides_of
        )
        prices = sorted(Price.objects.values_list("selling_unit__name", "retail", "jumla", "floor", "created_by_id"))
        # The goods on its shelves (DATA-9): every line of the stock book, by its product, side, kind and time, with a
        # medicine's lot and the day it expires.
        stock = sorted(
            StockMovement.objects.values_list(
                "product__name", "location__side__code", "type", "occurred_at", "quantity", "batch__lot_number"
            ),
            key=str,
        )
        lots = sorted(Batch.objects.values_list("product__name", "lot_number", "expiry_date"))
    return {
        "shop": (shop.name, shop.code, shop.kind),
        "sides": side_list,
        "people": people,
        "taps": taps,
        "meals": meals,
        "advances": advances,
        "sells": sells,
        "prices": prices,
        "stock": stock,
        "lots": lots,
    }


def row_counts() -> dict[str, int]:
    # How many rows each of Django's tables holds, read straight from PostgreSQL, past every manager and guard. The
    # names come from Django's own list of its tables, never from outside, and are quoted as PostgreSQL wants them.
    counts = {}
    with connection.cursor() as cursor:
        for table in connection.introspection.django_table_names(only_existing=True):
            cursor.execute(f"SELECT count(*) FROM {connection.ops.quote_name(table)}")
            counts[table] = cursor.fetchone()[0]
    return counts


def test_seed_demo_refuses_live_shop() -> None:
    # The real server's data, or a laptop's shop made by hand: the seed would wipe it with its flush. Refused before
    # anything is written: every table holds what it held, and no demo shop or person was made.
    live = create_shop(name="Duka Halisi", code="HALISI", sides=[NewSide("D", "Dawa")])
    before = row_counts()

    with pytest.raises(ValidationError) as refused:
        seed_demo(fresh=True)

    assert refused.value.code == "demo.other_shop"
    assert row_counts() == before
    assert list(Shop.objects.all()) == [live]


def test_seed_demo_refuses_a_live_shop_beside_the_demo_shop() -> None:
    # The likelier accident: the demo's own database, with a live shop beside the demo shop. A demo shop being there
    # must not let the seed wipe the other one.
    seed_demo(fresh=True)
    create_shop(name="Duka Halisi", code="HALISI", sides=[NewSide("D", "Dawa")])
    before = row_counts()

    with pytest.raises(ValidationError) as refused:
        seed_demo(fresh=True)

    assert refused.value.code == "demo.other_shop"
    assert row_counts() == before


def test_seed_demo_refuses_a_practice_shop() -> None:
    # A practice shop copies a live one (ADR-0014): not demo data either. Saved straight to the table, as only Django's
    # own form check stops it naming the demo shop, so this is the one database where a practice shop sits beside the
    # demo shop alone: still refused, as the seed asks for demo shops only, not for "no live shop".
    seed_demo(fresh=True)
    Shop.objects.create(name="Duka la Zoezi", code="ZOEZI", kind=ShopKind.PRACTICE, practice_of=the_demo_shop())
    before = row_counts()

    with pytest.raises(ValidationError) as refused:
        seed_demo(fresh=True)

    assert refused.value.code == "demo.other_shop"
    assert row_counts() == before


def test_seed_demo_refused_without_the_sign(settings: Settings) -> None:
    # The real server never sets DEMO_SEED, so even on its first day, before any shop exists, the seed can't put a
    # shop with a public password there (Jack, 8 Nov 2026).
    settings.DEMO_SEED = False

    with pytest.raises(ValidationError) as refused:
        seed_demo(fresh=True)

    assert refused.value.code == "demo.no_sign"
    assert not Shop.objects.exists()
    assert not User.objects.exists()


def test_seed_demo_refused_without_the_sign_writes_nothing(settings: Settings) -> None:
    # Without the sign, today's demo shop isn't wiped either: every table holds what it held.
    seed_demo(fresh=True)
    before = row_counts()
    settings.DEMO_SEED = False

    with pytest.raises(ValidationError):
        seed_demo(fresh=True)

    assert row_counts() == before


def test_seed_demo_is_repeatable(from_last_month: None) -> None:
    # The card's first box: the same shop every time. Built twice, both builds hold the same shop, sides, people, roles
    # and logins, and the shop as Jack chose it (8 Nov 2026). The taps' minutes are picked at random from a fixed seed
    # (TAPS_SEED, DATA-8), so both builds pick the same.
    seed_demo(fresh=True)
    first = what_the_shop_holds()
    seed_demo(fresh=True)
    second = what_the_shop_holds()

    assert first == second
    # The demo's working days, from the 1st of last month to yesterday (DATA-2): 50 on 28 November 2026.
    today = shop_today(the_demo_shop())
    working = working_days_from(first_of_last_month(today), today)
    # The taps, the same in both builds above (DATA-8), and as many as the card's days give: two a working day, but
    # none on Baraka's two absent days, the newest's and last month's own (DATA-2), and no Toka on Asha's day to decide.
    taps = first.pop("taps")
    assert Counter(name for name, _kind, _at in taps) == {
        "Asha": 2 * working - 1,
        "Baraka": 2 * working - 4,
        "Meneja": 2 * working,
    }
    # The meal money of those working days but one, 3,000 a day, typed by Meneja (WAGE-7).
    meals = first.pop("meals")
    assert len(meals) == len({day for day, _amount, _by in meals}) == working - 1
    assert {(str(amount), by) for _day, amount, by in meals} == {("3000.00", "Meneja")}
    # The three advances, typed by Meneja, with no note, as none is kept on the demo (WAGE-8): last month's own of
    # Asha's first (DATA-2), then the two newest.
    advances = first.pop("advances")
    assert [(name, str(amount), by, note) for name, _day, amount, by, note in advances] == [
        ("Asha", "15000.00", "Meneja", ""),
        ("Asha", "20000.00", "Meneja", ""),
        ("Baraka", "30000.00", "Meneja", ""),
    ]
    # What it sells, as its list says (CAT-3, apps/demo/products.py): each product on its sides, each unit with its
    # size, the first one the default; and each price set by the system, one for every unit the list prices.
    sells = first.pop("sells")
    assert sells == sorted(
        (
            item.name,
            item.sides,
            tuple(sorted((unit.name, Decimal(unit.factor), number == 0) for number, unit in enumerate(item.units))),
        )
        for item in products.DEMO_PRODUCTS
    )
    prices = first.pop("prices")
    assert len(prices) == sum(1 for item in products.DEMO_PRODUCTS for unit in item.units if unit.retail is not None)
    assert {by for *_amounts, by in prices} == {None}
    # Its goods, the same in both builds (DATA-9): the first day's and each Monday's since.
    assert len(first.pop("stock")) == len(goods.goods_arrivals(first_of_last_month(today), today))
    assert len(first.pop("lots")) == 7
    assert first == {
        "shop": ("Duka la Mfano", "DEMO", ShopKind.DEMO),
        "sides": [("D", "Dawa"), ("F", "Vyakula")],
        "people": [
            {
                "name": ("Asha Mfano", "Asha"),
                "email": None,
                "staff": False,
                "roles": [("seller", "D")],
                "keys": [],
                # A made-up rate from her first day, set by nobody (WAGE-1).
                "rates": [("10000.00", True, True, None)],
                "pin works": True,
                "password works": False,
            },
            {
                "name": ("Baraka Mfano", "Baraka"),
                "email": None,
                "staff": False,
                "roles": [("seller", "F")],
                "keys": [],
                "rates": [("10000.00", True, True, None)],
                "pin works": True,
                "password works": False,
            },
            {
                "name": ("Meneja Mfano", "Meneja"),
                "email": "meneja@example.com",
                "staff": False,
                "roles": [("manager", "every side")],
                # The owner's key to the shop's rules, so a visitor can try Badilisha (SHOP-5); to its workers, so a
                # visitor can try Wafanyakazi (PPL-4); to the meal money, so one can try Hela ya chakula (WAGE-7); and
                # to the pay's approval, so one can try Idhinisha (WAGE-3).
                "keys": [
                    ("meals.record", "every side"),
                    ("pay.approve", "every side"),
                    ("settings.manage", "every side"),
                    ("staff.manage", "every side"),
                ],
                "rates": [("15000.00", True, True, None)],
                "pin works": False,
                "password works": True,
            },
        ],
    }
    # Made again, not added to: one demo shop, and only its three people.
    assert Shop.objects.count() == 1
    assert User.objects.count() == 3


def test_seed_demo_opens_no_admin(client: Client) -> None:
    # The admin's login page has no rate limit yet (04 DATA-1, v1.8), and the demo's logins are public. Nobody the seed
    # makes is staff in Django's sense, so even the right password is turned away there: the form comes back (200)
    # instead of going on to the admin.
    seed_demo(fresh=True)

    assert not User.objects.filter(is_staff=True).exists()
    assert not User.objects.filter(is_superuser=True).exists()
    answer = client.post("/admin/login/", {"username": MANAGER_EMAIL, "password": MANAGER_PASSWORD, "next": "/admin/"})
    assert answer.status_code == 200
    # And nobody is logged in: a 200 alone could be any page.
    assert "_auth_user_id" not in client.session


def test_seed_demo_keeps_todays_shop() -> None:
    # The demo wakes from its 15-minute sleep and runs its start again: a demo shop made today stays, with whatever a
    # visitor did in it.
    seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.KEPT
    assert the_demo_shop() == made


def test_seed_demo_makes_todays_shop_again_without_its_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    # A deploy starts the new code on the demo the old code made that morning. A seed that sets one more rule than the
    # one that made it, as ATT-2's did, makes the shop again at once, so the deploy shows the new rule the same day.
    seed_demo(fresh=True)
    made = the_demo_shop()
    monkeypatch.setattr(services, "DEMO_RULES", (*services.DEMO_RULES, (CLOSING, "19:00")))

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert get_setting(CLOSING, shop, on=shop_today(shop)) == time(19, 0)
    # Then kept, as it holds them all now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_todays_shop_again_without_its_closures(monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its rules: a deploy whose seed closes one more day than the one that made this morning's demo, as ATT-8's
    # first did, makes the shop again at once, so the page shows the closure the same day.
    seed_demo(fresh=True)
    made = the_demo_shop()
    # The first day from tomorrow on that no real holiday takes, as two closures never share a day: with plain tomorrow,
    # this test failed on the day before every public holiday (found on 24 December). Never 29 February, as the list is
    # made for next year too, which may not have one.
    closed = [(first, last) for first, last, _ in services.coming_public_holidays(shop_today(made))]
    free = shop_today(made) + timedelta(days=1)
    while (free.month, free.day) == (2, 29) or any(first <= free <= last for first, last in closed):
        free += timedelta(days=1)
    extra = PublicHoliday("Siku ya mfano", free.month, free.day)
    monkeypatch.setattr(services, "PUBLIC_HOLIDAYS", (*services.PUBLIC_HOLIDAYS, extra))

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert Closure.objects.filter(first_day=free, name="Siku ya mfano").exists()
    # Then kept, as it holds them all now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_todays_shop_again_without_its_peoples_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its rules and closures: a deploy whose seed gives one of its people one more key than this morning's demo
    # holds, as PPL-4's gave Meneja staff.manage, makes the shop again at once, so the deploy shows what the key opens
    # the same day. Kept instead, the live demo went a whole day with no Wafanyakazi for Meneja (#275).
    seed_demo(fresh=True)
    made = the_demo_shop()
    meneja = next(person for person in services.PEOPLE if person.keys)
    # One of the owner's own, which neither a role of the demo nor the seed gives: only the grant added here can.
    more = replace(meneja, keys=(*meneja.keys, Permission.DRAWER_APPROVE))
    monkeypatch.setattr(services, "PEOPLE", tuple(more if person is meneja else person for person in services.PEOPLE))

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        staff = StaffMember.objects.get(display_name=meneja.display_name)
        assert PermissionGrant.objects.filter(
            staff=staff, permission=Permission.DRAWER_APPROVE, side__isnull=True
        ).exists()
    # Then kept, as its people hold them all now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_todays_shop_again_without_its_rates(monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its rules, closures and keys: a deploy whose seed pays one of its people a rate this morning's demo doesn't
    # hold, as WAGE-1's first deploy gives everyone one, makes the shop again at once, so Wafanyakazi shows the pay the
    # same day, and the month page (ATT-5) lists the workers.
    seed_demo(fresh=True)
    made = the_demo_shop()
    asha = next(person for person in services.PEOPLE if person.display_name == "Asha")
    raised = replace(asha, daily_rate="11000")
    monkeypatch.setattr(services, "PEOPLE", tuple(raised if person is asha else person for person in services.PEOPLE))

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert PayRate.objects.get(staff__display_name="Asha").daily_rate == Decimal("11000.00")
    # Then kept, as its people hold their rates now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_todays_shop_again_without_its_products(monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its rules: a deploy whose seed sells one more product than this morning's demo holds, as CAT-3's first
    # deploy sells two dozen, makes the shop again at once, so Bidhaa shows them the same day.
    seed_demo(fresh=True)
    made = the_demo_shop()
    more = DemoProduct("Jembe la mkono", ("F",), "pcs", ("hoe",))
    monkeypatch.setattr(products, "DEMO_PRODUCTS", (*products.DEMO_PRODUCTS, more))

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert Product.objects.filter(name="Jembe la mkono", created_by__isnull=True).exists()
    # Then kept, as it holds them all now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_stocks_both_sides() -> None:
    # Two dozen made-up products (CAT-3): most on one side, the mineral lick on both, each written by the system, and
    # two with nothing to sell by yet, for Bidhaa's "Bado haina bei". And the searches the card and the browser test
    # try find what they say: "kupe" the three tick medicines alone, through the tag Kupe; "bran" the pumba; "pmba" the
    # pumba alone, as close.
    seed_demo(fresh=True)
    shop = the_demo_shop()
    with shop_context(shop):
        sold = ProductSide.objects.filter(sold_here=True)
        on_dawa = set(sold.filter(side__code="D").values_list("product__name", flat=True))
        on_vyakula = set(sold.filter(side__code="F").values_list("product__name", flat=True))
        assert on_dawa & on_vyakula == {"Chumvi ya madini"}
        assert len(on_dawa | on_vyakula) == len(products.DEMO_PRODUCTS) >= 20
        assert not Product.objects.filter(created_by__isnull=False).exists()
        no_unit = Product.objects.exclude(pk__in=SellingUnit.objects.values("product_id"))
        assert set(no_unit.values_list("name", flat=True)) == {"Molasses"}
        unpriced = SellingUnit.objects.exclude(pk__in=Price.objects.values("selling_unit_id"))
        assert set(unpriced.values_list("product__name", flat=True)) == {"Sabuni ya mbwa"}

        def found(typed: str) -> tuple[set[str], bool]:
            answer = products_found(Product.objects.all(), typed)
            return {item.name for item in answer.products}, answer.close

        ticks = {"Amitraz 12.5% 100 ml", "Cypermethrin pour-on 500 ml", "Ivermectin 1% 50 ml"}
        assert found("kupe") == (ticks, False)
        assert found("tick") == (ticks, False)
        assert found("bran") == ({"Pumba ya mahindi"}, False)
        assert found("pmba") == ({"Pumba ya mahindi"}, True)


# The five products with a drawn photo (CAT-8; Jack: A), by name, and their files.
PICTURED = {
    "Pumba ya mahindi": "pumba.jpg",
    "Layers mash": "layers-mash.jpg",
    "Chumvi ya madini": "chumvi.jpg",
    "Ivermectin 1% 50 ml": "ivermectin.jpg",
    "Amitraz 12.5% 100 ml": "amitraz.jpg",
}


def test_seed_demo_shows_five_drawn_photos() -> None:
    # So a visitor's Bidhaa shows the feature: the five, each with its own drawing, set by the system, and no other
    # product with one, as most of a shop's products have none at first.
    seed_demo(fresh=True)
    shop = the_demo_shop()
    with shop_context(shop):
        pictured = Product.objects.filter(photo__isnull=False)
        assert {product.name for product in pictured} == set(PICTURED)
        for product in pictured:
            photo = product.photo
            assert photo is not None
            assert (photo.kind, photo.subject_id, photo.created_by_id) == (
                AttachmentKind.PRODUCT_PHOTO,
                product.pk,
                None,
            )
            with photo.file.open("rb") as kept:
                assert kept.read() == (products.PHOTOS / PICTURED[product.name]).read_bytes()


def test_the_drawn_photos_are_small_jpegs_made_from_their_drawings() -> None:
    # Each JPEG beside the SVG it was made from (frontend/scripts/draw-demo-photos.mjs), a JPEG by its first bytes, as
    # the server checks one, and under about 60 KB, as a phone shrinks a product's photo (PRODUCT_PHOTO).
    drawings = {path.stem for path in products.PHOTOS.glob("*.svg")}
    photos = {path.stem for path in products.PHOTOS.glob("*.jpg")}
    assert drawings == photos == {name.removesuffix(".jpg") for name in PICTURED.values()}
    for name in PICTURED.values():
        content = (products.PHOTOS / name).read_bytes()
        assert content.startswith(b"\xff\xd8\xff")
        assert len(content) <= 60 * 1024


def test_seed_demo_makes_todays_shop_again_without_its_photos(monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its products: CAT-8's deploy finds the demo an older seed made that morning, with no photo, and makes the
    # shop again at once, so Bidhaa shows the drawings the same day; no visitor can set one there.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(
            products, "DEMO_PRODUCTS", tuple(replace(item, photo=None) for item in products.DEMO_PRODUCTS)
        )
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert Product.objects.filter(photo__isnull=False).count() == len(PICTURED)
    # Then kept, as it holds them now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_puts_goods_on_every_shelf(three_weeks: None) -> None:
    # Every product with a kipimo is on the shelf of each side that sells it, in its base unit (S2): the first day's
    # goods and a week's more each Monday since. 21 days back hold three Mondays; only when the first of them is the
    # first day itself, whose goods are its opening, do two bring more. Pumba: 30 bags of 50 kg, then 12.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    today = shop_today(shop)
    first_day = today - timedelta(days=21)
    weeks = 2 if first_day.weekday() == 0 else 3
    with shop_context(shop):
        held = {
            (name, side): quantity
            for name, side, quantity in StockBalance.objects.filter(batch__isnull=True).values_list(
                "product__name", "location__side__code", "quantity"
            )
        }
        on_a_shelf = set(StockBalance.objects.values_list("product__name", "location__side__code"))
        with_a_kipimo = {(item.name, side) for item in products.DEMO_PRODUCTS if item.units for side in item.sides}
        book = list(StockMovement.objects.select_related("location").order_by("occurred_at"))
    assert on_a_shelf == with_a_kipimo
    assert all(quantity > 0 for quantity in held.values())
    assert held["Pumba ya mahindi", "F"] == (30 + 12 * weeks) * 50
    assert held["Amitraz 12.5% 100 ml", "D"] == (35 + 14 * weeks) * Decimal("0.1")
    # The mineral lick on both shelves, as many on each, in kilos: a kipande is 2 kg.
    assert held["Chumvi ya madini", "D"] == held["Chumvi ya madini", "F"] == (36 + 8 * weeks) * 2
    # The first day's lines are its opening, every later one a Monday's goods; none on the day the demo is made, and
    # each by the system, on its own shelf, as no delivery or count is built yet.
    zone = ZoneInfo(shop.timezone)
    days = {(line.type, line.occurred_at.astimezone(zone).date()) for line in book}
    assert {day for type_, day in days if type_ == MovementType.OPENING} == {first_day}
    mondays = {day for type_, day in days if type_ == MovementType.RECEIPT}
    assert len(mondays) == weeks
    assert all(day.weekday() == 0 and first_day < day < today for day in mondays)
    assert {(line.created_by_id, line.source_type) for line in book} == {(None, "stock_location")}
    assert all(line.source_id == line.location_id for line in book)


def test_the_demos_goods_come_on_the_first_day_and_every_monday() -> None:
    # From the dates alone, for a demo made on any day of 2026 to 2028, as a test run on a Thursday never meets a Monday
    # morning: the first day's goods are its opening, every Monday after it brings the week's, and none is dated the day
    # the demo is made or later, as it is made in that day's first hour.
    week = sorted(
        (item.product, side)
        for item in goods.DEMO_GOODS
        if item.each_week
        for side in next(sold.sides for sold in products.DEMO_PRODUCTS if sold.name == item.product)
    )
    for n in range((date(2029, 1, 1) - date(2026, 1, 1)).days):
        today = date(2026, 1, 1) + timedelta(days=n)
        first_day = first_of_last_month(today)
        by_day: dict[date, list[goods.Arrival]] = {}
        for arrival in goods.goods_arrivals(first_day, today):
            by_day.setdefault(arrival.day, []).append(arrival)
        opening = by_day.pop(first_day)
        assert {arrival.type for arrival in opening} == {MovementType.OPENING}, today
        after = (first_day + timedelta(days=back) for back in range(1, (today - first_day).days))
        assert list(by_day) == [day for day in after if day.weekday() == 0], today
        for lorry in by_day.values():
            assert {arrival.type for arrival in lorry} == {MovementType.RECEIPT}, today
            assert sorted((arrival.product, arrival.side) for arrival in lorry) == week, today


def test_seed_demo_medicines_have_lots_that_expire(three_weeks: None) -> None:
    # The five products that track lots (S3), each with its lots and the day they expire, counted from the day the demo
    # is made, so on any morning one lot expired a week ago, one ends within 30 days and one within 90: the three the
    # expiry list shows (STK-11).
    seed_demo(fresh=True)

    shop = the_demo_shop()
    today = shop_today(shop)
    with shop_context(shop):
        medicines = set(Product.objects.filter(tracks_batches=True).values_list("name", flat=True))
        lots = {
            (name, lot): (expires - today).days
            for name, lot, expires in Batch.objects.values_list("product__name", "lot_number", "expiry_date")
            # A lot with no day would be left out here, and the seven counted below would be fewer.
            if expires is not None
        }
        held = StockBalance.objects.filter(batch__isnull=False)
        assert held.count() == len(lots) == 7
        assert not held.filter(quantity__lte=0).exists()
    assert len(medicines) == 5
    assert {name for name, _lot in lots} == medicines
    assert sorted(left for left in lots.values() if left <= 90) == [-7, 25, 80]
    assert all(left > 365 for left in lots.values() if left > 90)


def test_seed_demo_makes_todays_shop_again_without_its_goods(monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its products: DATA-9's deploy finds the demo an older seed made that morning, its shelves empty, and makes
    # the shop again at once, so the counter shows its goods the same day.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(goods, "DEMO_GOODS", ())
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert StockBalance.objects.exists()
    # Then kept, as it holds them now.
    assert seed_demo() == Seeded.KEPT


def the_past_sales(shop: Shop) -> list[PastSale]:
    # The shop's sales of the days before today, oldest first, in the shape the seed works them out in
    # (apps/demo/past_sales.py), so a test may ask that the two are the same. The caller opens the shop.
    lines = defaultdict(list)
    for line in SaleLine.objects.select_related("product", "selling_unit").order_by("created_at", "id"):
        lines[line.sale_id].append(SoldLine(line.product.name, line.selling_unit.name, line.quantity, line.unit_price))
    return [
        PastSale(
            sale.occurred_at,
            sale.side.code,
            sale.created_by.display_name if sale.created_by else "nobody",
            tuple(lines[sale.pk]),
        )
        for sale in Sale.objects.filter(business_date__lt=shop_today(shop))
        .select_related("side", "created_by")
        .order_by("occurred_at")
    ]


def test_seed_demo_sells_on_every_day_before_today(three_weeks: None, with_past_sales: None) -> None:
    # What Mauzo shows on the demo (SALE-17, DATA-9): sales on every working day before today, on both sides, and none
    # today, which waits for the visitor's own. The very ones the seed works out from the dates alone, so the rules
    # proven of those with no database (test_past_sales.py) hold of the shop's too: who was at work, what the shelf
    # held, no medicine sold. And two resets on one day sell the same, as working them out twice gives the same.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    today = shop_today(shop)
    first = services._history_starts(today)
    worked_out = services._past_sales(today, ZoneInfo(shop.timezone))
    assert worked_out == services._past_sales(today, ZoneInfo(shop.timezone))
    with shop_context(shop):
        assert the_past_sales(shop) == sorted(worked_out, key=lambda sale: sale.at)
        assert not Sale.objects.filter(business_date__gte=today).exists()

        # The page's own sums, as Meneja reads them: a row for each working day, and the sides and the rows both adding
        # up to the whole, worked out here from the lines, not from the sales' stored totals.
        totals = sales_totals(Sale.objects.all(), seen=None, first=first, last=today, by=RowsBy.DAY)
        money = {code: Decimal(0) for code in ("D", "F")}
        for sale in worked_out:
            money[sale.side] += sum((line.quantity * line.price for line in sale.lines), Decimal(0))
        assert [row.date for row in reversed(totals.rows)] == [
            day for day in (first + timedelta(days=n) for n in range((today - first).days)) if day.weekday() != 6
        ]
        assert {side.side.code: side.sold.total for side in totals.sides} == money
        assert all(side.sold.count for side in totals.sides)
        assert totals.whole.total == sum(row.sold.total for row in totals.rows) == sum(money.values())

        # Paid in cash, all of it, into the drawer of the sale's own side, on the day it was sold.
        paid = Payment.objects.values_list("side__code", "account__kind", "method").annotate(money=Sum("amount"))
        assert {tuple(row) for row in paid} == {
            (code, PaymentAccountKind.CASH_DRAWER, PaymentMethod.CASH, amount) for code, amount in money.items()
        }
        assert set(Payment.objects.values_list("received_at", flat=True)) == {sale.at for sale in worked_out}

        # Each sale took its goods off the shelf: what is left is what came less what was sold, and never below 0.
        left: defaultdict[str, Decimal] = defaultdict(Decimal)
        for movement in StockMovement.objects.select_related("product"):
            left[movement.product.name] += movement.quantity
        assert StockMovement.objects.filter(type=MovementType.SALE).count() == sum(len(s.lines) for s in worked_out)
        held: defaultdict[str, Decimal] = defaultdict(Decimal)
        for balance in StockBalance.objects.select_related("product"):
            held[balance.product.name] += balance.quantity
            assert balance.quantity >= 0, balance.product.name
        assert held == left


def test_seed_demo_sales_come_from_a_laptop_on_each_side(three_weeks: None, with_past_sales: None) -> None:
    # A sale is of the side of the laptop that made it (SALE-15), so Dawa's come from one laptop and Vyakula's from
    # another, each with its receipts numbered from 1 with none missing, in the order they were sold, as a shop's are
    # (SALE-4). And the sales raise no flag of their own: Tofauti keeps the three it was given to try (CTRL-4).
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        laptops = {device.home_side.code: device for device in Device.objects.select_related("home_side")}
        assert {code: device.name for code, device in laptops.items()} == {
            "D": "Laptop ya Dawa",
            "F": "Laptop ya Vyakula",
        }
        for code, laptop in laptops.items():
            sales = Sale.objects.filter(device=laptop).order_by("occurred_at")
            numbers = [f"{code}{laptop.code}-{count:04}" for count in range(1, len(sales) + 1)]
            assert [sale.number for sale in sales] == numbers
            assert {sale.side.code for sale in sales} == {code}
            # So the next sale on that laptop would carry on from there (a laptop filled again asks for this).
            assert last_receipt_number(laptop) == len(sales) > 0

            # Its records are numbered from 1 too, taps, openings and sales in one row, in the order of the clock on the
            # wall: a later number with an earlier time would say its clock moved (ATT-1). Dawa's also holds the taps.
            accepted = PushedDocument.objects.filter(device=laptop, status=PushedStatus.ACCEPTED).order_by("device_seq")
            times = [line.client_time for line in accepted]
            taps = AttendanceEvent.objects.filter(device=laptop).count()
            openings = DrawerSession.objects.filter(opening_device=laptop).count()
            assert openings > 0
            assert [line.device_seq for line in accepted] == list(range(1, len(sales) + openings + taps + 1))
            assert times == sorted(times)
            assert (taps > 0) == (code == "D")

        assert sorted(Flag.objects.values_list("kind", "status", "side__code")) == [
            (FlagKind.DEVICE_GAP, FlagStatus.OPEN, "D"),
            (FlagKind.DEVICE_GAP, FlagStatus.RESOLVED, "D"),
            (FlagKind.INVALID_DOCUMENT, FlagStatus.OPEN, None),
        ]
        # The record that came late is a tap, never a sale: the last one the server took from Dawa's laptop.
        late = PushedDocument.objects.filter(device=laptops["D"], status=PushedStatus.ACCEPTED).latest("received_at")
        assert late.type == "clock"


def test_seed_demo_makes_todays_shop_again_without_its_sales(
    monkeypatch: pytest.MonkeyPatch, with_past_sales: None
) -> None:
    # As for its goods: DATA-9's deploy finds the demo an older seed made that morning, with days and goods but nothing
    # sold, and makes the shop again at once, so Mauzo has its months the same day. A week of days is enough to ask.
    monkeypatch.setattr(services, "_history_starts", lambda today: today - timedelta(days=7))
    with monkeypatch.context() as older_seed:
        older_seed.setattr(services, "_past_sales", lambda today, zone: [])
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert Sale.objects.exists()
    # Then kept, as it holds them now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_opens_each_drawer_before_its_first_sale(three_weeks: None, with_past_sales: None) -> None:
    # The start of a drawer's day (CASH-1), on every working day before today and on both sides: the very openings the
    # seed works out from the dates alone, so the rules proven of those with no database (test_past_openings.py) hold of
    # the shop's too. Every cash sale is in its own day's session, and today's drawer waits for the visitor.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    today = shop_today(shop)
    worked_out = services._past_openings(today, ZoneInfo(shop.timezone))
    with shop_context(shop):
        days = DrawerSession.objects.select_related("side", "opened_by", "opening_device__home_side", "account")
        assert sorted(
            (day.business_date, day.side.code, day.opened_by and day.opened_by.display_name, day.opened_at)
            for day in days
        ) == sorted((opening.at.date(), opening.side, opening.opener, opening.at) for opening in worked_out)
        # Exact, and in the side's own drawer, typed on the side's own laptop.
        amounts = {(opening.at.date(), opening.side): opening.cash for opening in worked_out}
        for day in days:
            assert day.opening_cash == amounts[day.business_date, day.side.code]
            assert day.opening_device is not None
            assert day.opening_device.home_side == day.side
            assert day.account.kind == PaymentAccountKind.CASH_DRAWER
        assert not days.filter(business_date__gte=today).exists()

        # Each payment in the day of its own drawer and date (M9), after that drawer was opened.
        payments = Payment.objects.select_related("drawer_session")
        assert payments
        for payment in payments:
            its_day = payment.drawer_session
            assert its_day is not None
            assert its_day.opened_at is not None
            assert its_day.account_id == payment.account_id
            assert its_day.business_date == shop_day(shop, payment.received_at)
            assert its_day.opened_at < payment.received_at


def test_seed_demo_makes_todays_shop_again_without_its_openings(
    monkeypatch: pytest.MonkeyPatch, with_past_sales: None
) -> None:
    # As for its sales: CASH-1's deploy finds the demo an older seed made that morning, whose cash is in no drawer's
    # day, and makes the shop again at once. A week of days is enough to ask.
    monkeypatch.setattr(services, "_history_starts", lambda today: today - timedelta(days=7))
    with monkeypatch.context() as older_seed:
        older_seed.setattr(services, "_past_openings", lambda today, zone: [])
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert DrawerSession.objects.filter(opened_at__isnull=False).exists()
    # Then kept, as it holds them now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_stops_when_a_sale_is_flagged(monkeypatch: pytest.MonkeyPatch) -> None:
    # A sale nobody at the shop could have made is accepted, then flagged, as any laptop's is (SYNC-5): Baraka sells
    # Vyakula, and holds no key on Dawa's laptop. On the demo it says the seed is wrong, so the reset stops, and the
    # demo made before stays.
    seed_demo(fresh=True)
    made = the_demo_shop()
    amitraz = next(item for item in products.DEMO_PRODUCTS if item.name.startswith("Amitraz"))
    retail = amitraz.units[0].retail
    assert retail is not None
    line = SoldLine(amitraz.name, amitraz.units[0].name, Decimal(1), Decimal(retail))
    his = PastSale(timezone.now(), "D", "Baraka", (line,))
    monkeypatch.setattr(services, "_past_sales", lambda today, zone: [his])

    with pytest.raises(RuntimeError, match=r"flagged the demo's records.*permission_break"):
        seed_demo(fresh=True)
    assert the_demo_shop() == made


def test_seed_demo_makes_todays_shop_again_without_its_taps(three_weeks: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # As for its rules, closures, keys and rates: DATA-8's deploy finds the demo the older seed made that morning, with
    # no day before today, and makes the shop again at once, so the month page (ATT-5) shows its weeks the same day.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(services, "_history_starts", lambda today: today)
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert AttendanceEvent.objects.exists()
    # Then kept, as it holds them now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_todays_shop_again_with_three_weeks_only(
    from_last_month: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DATA-2's deploy finds the demo DATA-8's seed made that morning, from 21 days back, and makes the shop again at
    # once, so last month is whole the same day: the checks count the taps and the meal money from the 1st of last
    # month, at least 28 days back.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(services, "_history_starts", lambda today: today - timedelta(days=21))
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    shop = the_demo_shop()
    assert shop != made
    with shop_context(shop):
        assert StaffMember.objects.filter(started_on=first_of_last_month(shop_today(shop))).count() == 3
    # Then kept, as it holds them now.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_keeps_todays_shop_with_its_taps(three_weeks: None) -> None:
    # The demo wakes from its 15-minute sleep: a demo made today with its weeks stays, with a visitor's work in it. A
    # check that never found the taps would make it again at every wake-up. The visitor's work here: Asha's Ingia this
    # morning, on the visitor's own laptop (Jaribu demo), which the check never counts, as it counts the days before
    # today (DATA-8's review).
    seed_demo(fresh=True)
    made = the_demo_shop()
    visitors_laptop = register_demo_device().device
    now = timezone.now()
    with shop_context(made):
        asha = StaffMember.objects.get(display_name="Asha")
        tapped = Sent(
            id=uuid.uuid7(),
            type="clock",
            schema_version=2,
            device_seq=1,
            client_time=now,
            created_by=asha.pk,
            payload={"kind": "in", "last_server_time": now.isoformat(), "no_photo": "demo"},
        )
        answers = push(
            visitors_laptop, [tapped], received_at=now, sent_at=now, unsent_count=0, app_version="dev", outages=[]
        )
    assert [answer.status for answer in answers] == [PushedStatus.ACCEPTED]

    assert seed_demo() == Seeded.KEPT
    assert the_demo_shop() == made
    with shop_context(made):
        assert AttendanceEvent.objects.filter(pk=tapped.id).exists()


def test_seed_demo_keeps_its_peoples_rates_as_made() -> None:
    # Every visitor logs in as Meneja, who holds both keys a rate needs, so a visitor can try Weka malipo on a worker
    # they add (WAGE-1), with no note. The seed's people keep their rates: a visitor's 1 shilling for Asha would show to
    # every visitor after, until the morning's seed (demo.people_fixed); and Meneja can't set his own (staff.own is
    # never reached: his own login is the seed's too).
    seed_demo(fresh=True)

    with shop_context(the_demo_shop()):
        meneja = StaffMember.objects.select_related("shop").get(display_name="Meneja")
        for nickname in ("Asha", "Baraka", "Meneja"):
            person = StaffMember.objects.get(display_name=nickname)
            with pytest.raises(ValidationError) as setting:
                set_pay_rate(person, daily_rate=Decimal("1"), effective_from=person.started_on, by=meneja)
            assert setting.value.code == "demo.people_fixed", nickname
        juma = add_worker(shop=meneja.shop, full_name="Juma Mfano", display_name="Juma", by=meneja)
        rate = set_pay_rate(juma, daily_rate=Decimal("9000"), effective_from=juma.started_on, by=meneja)
        assert rate.created_by_id == meneja.pk
    # Still kept: the visitor's own worker's rate leaves the seed's as they were.
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_todays_shop_again_when_a_seed_persons_key_ended() -> None:
    # A key taken away is no key (PPL-7): if one of the seed's people lost a key the seed gives them, which only the
    # system can do there (demo.people_fixed), the demo is made again, so Meneja's page works for the next visitor.
    seed_demo(fresh=True)
    made = the_demo_shop()
    meneja = next(person for person in services.PEOPLE if person.keys)
    with shop_context(made):
        staff = StaffMember.objects.get(display_name=meneja.display_name)
        [key] = PermissionGrant.objects.filter(staff=staff, permission=meneja.keys[0], side__isnull=True)
        end_permission(key, reason="Jaribio la mfumo", by=None)

    assert seed_demo() == Seeded.MADE
    assert the_demo_shop() != made


def test_seed_demo_keeps_a_shop_whose_closure_a_visitor_changed() -> None:
    # A visitor moves the last day of one of the seed's closures, and cancels another: today's demo still holds what
    # the seed made, so the demo's next wake-up keeps it, and the visitor's work with it.
    seed_demo(fresh=True)
    shop = the_demo_shop()
    with shop_context(shop):
        first, second = Closure.objects.order_by("first_day")[:2]
        Closure.objects.filter(pk=first.pk).update(last_day=first.last_day + timedelta(days=1))
        Closure.objects.filter(pk=second.pk).update(status=ClosureStatus.CANCELLED)
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_makes_yesterdays_shop_again() -> None:
    # The night's redeploy, or the first wake-up of a new day: a demo shop made yesterday is wiped and made again.
    # The day is the shop's own: a whole day back is yesterday in Arusha at any hour.
    seed_demo(fresh=True)
    yesterdays = the_demo_shop()
    Shop.objects.filter(pk=yesterdays.pk).update(created_at=timezone.now() - timedelta(days=1))

    assert seed_demo() == Seeded.MADE
    assert not Shop.objects.filter(pk=yesterdays.pk).exists()
    assert Shop.objects.count() == 1


def test_seed_demo_makes_the_shop_again_after_midnight_in_arusha(monkeypatch: pytest.MonkeyPatch) -> None:
    # Made at 20:50 UTC, 23:50 in Arusha; started at 21:10 UTC the same UTC day, 00:10 in Arusha the next. A new day
    # in the shop's time: made again. Read in UTC, both are 3 March and the shop would wrongly be kept.
    seed_demo(fresh=True)
    made = the_demo_shop()
    Shop.objects.filter(pk=made.pk).update(created_at=datetime(2026, 3, 3, 20, 50, tzinfo=UTC))
    monkeypatch.setattr(timezone, "now", lambda: datetime(2026, 3, 3, 21, 10, tzinfo=UTC))

    assert seed_demo() == Seeded.MADE
    assert not Shop.objects.filter(pk=made.pk).exists()


def test_seed_demo_keeps_a_shop_made_after_midnight_in_arusha(monkeypatch: pytest.MonkeyPatch) -> None:
    # Made at 21:10 UTC, 00:10 on 4 March in Arusha; started at 00:30 UTC on 4 March, 03:30 in Arusha. The same day in
    # the shop's time: kept. Read in UTC, 3 March and 4 March differ and the shop would wrongly be made again. Made at
    # that moment, not today: the shop then holds 4 March's coming holidays, as one made then would, and the seed keeps
    # a shop only if it holds its day's (ATT-8).
    made_at = datetime(2026, 3, 3, 21, 10, tzinfo=UTC)
    monkeypatch.setattr(timezone, "now", lambda: made_at)
    seed_demo(fresh=True)
    made = the_demo_shop()
    Shop.objects.filter(pk=made.pk).update(created_at=made_at)
    monkeypatch.setattr(timezone, "now", lambda: datetime(2026, 3, 4, 0, 30, tzinfo=UTC))

    assert seed_demo() == Seeded.KEPT
    assert the_demo_shop() == made


def test_seed_demo_makes_the_shop_on_an_empty_database() -> None:
    # The browser tests' new database, or the demo's after its 30 days: no demo shop yet, so a plain start makes one.
    assert seed_demo() == Seeded.MADE
    assert the_demo_shop().kind == ShopKind.DEMO


def test_seed_demo_keeps_every_row_the_migrations_made() -> None:
    # The wipe empties every table, and Django makes only its own rows (content types, permissions) again after it. A
    # migration that writes rows of its own, as catalog's 0001 writes the four units (CAT-1), would lose them from the
    # demo every night, so the seed writes them again (write_units). The next migration that writes rows turns this
    # red, until the seed learns to make them again too, or the reset changes.
    before = row_counts()

    seed_demo(fresh=True)

    after = row_counts()
    assert {table: after[table] for table, count in before.items() if count and after[table] < count} == {}


def test_seed_demo_command_says_what_it_did_with_no_logins() -> None:
    # One line at the start and one at the end (ops rule), and none holds a name, an email, a PIN or the password: the
    # demo's log is open to whoever runs it (privacy rule).
    out = StringIO()

    call_command("seed_demo", "--fresh", stdout=out)
    call_command("seed_demo", stdout=out)

    lines = out.getvalue().splitlines()
    assert lines == [
        "demo seed: start",
        "demo seed: made the demo shop, with 3 people",
        "demo seed: start",
        "demo seed: kept today's demo shop",
    ]


def test_seed_demo_command_stops_with_the_reason(settings: Settings) -> None:
    # A refusal is the command's error: Django prints the reason and exits with 1, so the demo's start (`set -e`) stops
    # instead of serving a database it shouldn't.
    settings.DEMO_SEED = False

    with pytest.raises(CommandError, match="DEMO_SEED=yes is not set"):
        call_command("seed_demo", stdout=StringIO())


class _Deadlock(Exception):
    # Stands in for psycopg's own error, which Django wraps in its OperationalError: the code is all the seed reads.
    sqlstate = "40P01"


def flush_that_clashes(monkeypatch: pytest.MonkeyPatch, times: int, sqlstate: str = "40P01") -> list[str]:
    # The seed's flush, failing as PostgreSQL ends it the first `times` calls, then running for real. Returns the calls.
    # Django's own call_command, the one the seed imports, so the real flush runs after the clashes.
    real = call_command
    calls: list[str] = []

    def flush(*args: Any, **kwargs: Any) -> None:
        calls.append(args[0])
        if len(calls) <= times:
            cause = _Deadlock()
            cause.sqlstate = sqlstate
            raise OperationalError("deadlock detected") from cause
        real(*args, **kwargs)

    monkeypatch.setattr(services, "call_command", flush)
    return calls


def test_seed_demo_tries_again_once_after_a_deadlock(monkeypatch: pytest.MonkeyPatch) -> None:
    # The nightly deploy: the old demo's request and the new start's wipe met halfway, and PostgreSQL ended the wipe.
    # One more try makes the shop, as if nothing happened.
    calls = flush_that_clashes(monkeypatch, times=1)

    assert seed_demo(fresh=True) == Seeded.MADE
    assert calls == ["flush", "flush"]
    assert the_demo_shop().kind == ShopKind.DEMO


def test_seed_demo_stops_after_a_second_deadlock(monkeypatch: pytest.MonkeyPatch) -> None:
    # Twice in a row is no passing clash: the start stops, and the deploy's smoke test shows it red.
    calls = flush_that_clashes(monkeypatch, times=2)

    with pytest.raises(OperationalError):
        seed_demo(fresh=True)
    assert calls == ["flush", "flush"]
    assert not Shop.objects.exists()


def test_seed_demo_stops_at_once_on_another_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    # Any other database error (here, permission denied) isn't a clash that passes: no second try.
    calls = flush_that_clashes(monkeypatch, times=1, sqlstate="42501")

    with pytest.raises(OperationalError):
        seed_demo(fresh=True)
    assert calls == ["flush"]


def test_seed_demo_switches_its_sides_on() -> None:
    # A demo shows a shop at work, so both its sides are switched on, as an owner would switch a real shop's on once he
    # starts using it (ADR-0033). A new side starts off (SHOP-2), so the seed does it, as the system (switch_side).
    seed_demo(fresh=True)

    with shop_context(the_demo_shop()):
        assert {(side.code, side.is_live) for side in Side.objects.all()} == {("D", True), ("F", True)}


def test_seed_demo_gives_each_side_its_band() -> None:
    # The demo shows each side's band under the top bar (SHOP-4): Dawa blue, Vyakula striped, like the Foods bags
    # (UI-8). A visitor can't change either (demo.sides_fixed), so every visitor sees the same two.
    seed_demo(fresh=True)

    with shop_context(the_demo_shop()):
        assert {(side.code, side.band) for side in Side.objects.all()} == {("D", "blue"), ("F", "striped")}


def test_seed_demo_lets_its_manager_change_the_shops_rules() -> None:
    # The demo has no owner, and a manager alone may not change the shop's rules (settings.manage is one of the
    # owner's own, spec §6). Meneja holds that key besides the role, on the whole shop, so a visitor can try
    # Badilisha on Mipangilio ya duka (Jack, SHOP-5). Not the Owner's whole role: the demo's people stay as the seed
    # made them, which the Owner's role would let a visitor change (see the test below, PPL-4).
    seed_demo(fresh=True)

    with shop_context(the_demo_shop()):
        meneja = StaffMember.objects.get(display_name="Meneja")
        asha = StaffMember.objects.get(display_name="Asha")
        assert "settings.manage" in effective_permissions(meneja, None)
        for side in Side.objects.all():
            assert "settings.manage" in effective_permissions(meneja, side)
        # The sellers change no rule.
        assert "settings.manage" not in effective_permissions(asha, None)


def test_seed_demo_lets_a_visitor_manage_the_workers_they_add() -> None:
    # Every visitor logs in as Meneja, who holds staff.manage on the whole shop, so a visitor can try Wafanyakazi: add a
    # worker, then suspend him (Jack, PPL-4: A). The seed's people stay as made, so no visitor takes Asha or Baraka off
    # another visitor's PIN tiles, nor stops Meneja's one tap (demo.people_fixed; Meneja can't change himself).
    seed_demo(fresh=True)

    with shop_context(the_demo_shop()):
        meneja = StaffMember.objects.select_related("shop").get(display_name="Meneja")
        assert "staff.manage" in effective_permissions(meneja, None)
        juma = add_worker(shop=meneja.shop, full_name="Juma Mfano", display_name="Juma", by=meneja)
        assert suspend(juma, by=meneja, reason="Jaribio").status == "suspended"
        # Meneja among them: a visitor who suspended him, or marked him left, through his own login, would lock every
        # visitor after out of the office and stop every one tap.
        for nickname in ("Asha", "Baraka", "Meneja"):
            person = StaffMember.objects.get(display_name=nickname)
            with pytest.raises(ValidationError) as suspending:
                suspend(person, by=meneja, reason="Jaribio")
            with pytest.raises(ValidationError) as leaving:
                mark_left(person, left_on=person.started_on, by=meneja, reason="Jaribio")
            assert suspending.value.code == leaving.value.code == "demo.people_fixed", nickname
            assert StaffMember.objects.get(pk=person.pk).status == "active"


def test_seed_demo_closes_on_the_coming_public_holidays() -> None:
    # ATT-9's page shows a shop's closures, and a visitor tries Ondoa and a new last day on them (ATT-8): the demo
    # closes on the next three public holidays, added by the system, from the shop's own today.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    today = shop_today(shop)
    with shop_context(shop):
        rows = Closure.objects.order_by("first_day")
        assert [(row.first_day, row.last_day, row.name, row.status, row.created_by) for row in rows] == [
            (first, last, name, ClosureStatus.ACTIVE, None) for first, last, name in coming_public_holidays(today)
        ]
    assert len(coming_public_holidays(today)) == 3


def test_coming_public_holidays() -> None:
    # The next three fixed-date public holidays from a day, that day's own among them; Krismasi and the day after as one
    # closure of two days. One that began before the day is left out: a closure can't start in the past.
    uhuru = (date(2026, 12, 9), date(2026, 12, 9), "Siku ya Uhuru")
    krismasi = (date(2026, 12, 25), date(2026, 12, 26), "Krismasi")
    mwaka_mpya = (date(2027, 1, 1), date(2027, 1, 1), "Mwaka Mpya")
    mapinduzi = (date(2027, 1, 12), date(2027, 1, 12), "Mapinduzi ya Zanzibar")
    karume = (date(2027, 4, 7), date(2027, 4, 7), "Siku ya Karume")
    assert coming_public_holidays(date(2026, 11, 16)) == [uhuru, krismasi, mwaka_mpya]
    assert coming_public_holidays(date(2026, 12, 25)) == [krismasi, mwaka_mpya, mapinduzi]
    # On the 26th Krismasi has begun, so the year's last ones come from the next year.
    assert coming_public_holidays(date(2026, 12, 26)) == [mwaka_mpya, mapinduzi, karume]


def test_seed_demo_starts_on_the_first_of_last_month(from_last_month: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # DATA-2: the demo's first day is the 1st of the month before today's, so it always holds one month whole and over,
    # and the month before that has nobody to pay. Mid-month, on a month's first day, across a year's end, and on the
    # last day of a month after February's 28 days.
    assert services._history_starts(date(2026, 11, 28)) == date(2026, 10, 1)
    assert services._history_starts(date(2026, 12, 1)) == date(2026, 11, 1)
    assert services._history_starts(date(2027, 1, 1)) == date(2026, 12, 1)
    assert services._history_starts(date(2027, 3, 31)) == date(2027, 2, 1)
    # And the seed itself, made on 1 January 2027, across the year's end (DATA-2's review): every part it starts starts
    # on 1 December 2026, a Tuesday, a working day: the rules, each person's first day and rate, the first tap and the
    # first meal money; and its laptop last heard from the server at 06:50 that morning. 06:00 UTC is 09:00 in Arusha.
    stop_the_clock(monkeypatch, datetime(2027, 1, 1, 6, 0, tzinfo=UTC))
    seed_demo(fresh=True)

    shop = the_demo_shop()
    first = date(2026, 12, 1)
    zone = ZoneInfo(shop.timezone)
    with shop_context(shop):
        assert set(Setting.objects.filter(created_by__isnull=True).values_list("effective_from", flat=True)) == {first}
        assert set(StaffMember.objects.values_list("started_on", flat=True)) == {first}
        assert set(PayRate.objects.values_list("effective_from", flat=True)) == {first}
        taps = list(AttendanceEvent.objects.order_by("client_time"))
        # Every seed tap has the laptop's time; only a tap added in the office has none (ATT-13).
        first_tap = taps[0].client_time
        assert first_tap is not None
        assert first_tap.astimezone(zone).date() == first
        assert {tap.last_server_time for tap in taps} == {datetime(2026, 12, 1, 6, 50, tzinfo=zone)}
        assert MealMoney.objects.order_by("date").values_list("date", flat=True)[0] == first


def test_seed_demo_sets_its_fines_and_switches_attendance_on(three_weeks: None) -> None:
    # A shop's fines start at nothing, as this public repo names no real amount (rule 10), so the demo types made-up
    # ones, and a visitor sees a late day's fine. Attendance is on (ADR-0033), so its laptops keep Mahudhurio (ATT-2):
    # from the seed's first day, as are the fines and each person's first day and rate, so the book counts the days the
    # demo's laptop tapped on (DATA-8). The day before, the shop had no attendance and no fines. The first day here is
    # three weeks back, the test's span; on the demo, the 1st of last month (DATA-2, the test above).
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        first_day = shop_today(shop) - timedelta(days=21)
        assert get_setting(ATTENDANCE_ON, shop, on=first_day) is True
        assert get_setting(LATE_FINE, shop, on=first_day) == Decimal("500.00")
        assert get_setting(SECOND_FINE, shop, on=first_day) == Decimal("1500.00")
        assert get_setting(ATTENDANCE_ON, shop, on=first_day - timedelta(days=1)) is False
        # Set by the system, with no note, as no person of the demo set them.
        rows = Setting.objects.order_by("key")
        assert [(row.key, row.effective_from, row.note, row.created_by) for row in rows] == [
            ("attendance.enabled", first_day, "", None),
            ("attendance.late_fine", first_day, "", None),
            ("attendance.second_fine", first_day, "", None),
        ]
        assert set(StaffMember.objects.values_list("started_on", flat=True)) == {first_day}
        assert set(PayRate.objects.values_list("effective_from", flat=True)) == {first_day}


def test_seed_demo_last_month_can_be_approved(from_last_month: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # DATA-2's first box: on 28 November, mid-month, when DATA-8's 21 days held no month whole, the demo holds the
    # whole of October, over, with no day of it waiting. So Meneja, who holds the approval's keys (WAGE-3), approves it
    # at once, everyone's pay in one tap, as a visitor does on Mishahara. 06:00 UTC is 09:00 in Arusha.
    stop_the_clock(monkeypatch, datetime(2026, 11, 28, 6, 0, tzinfo=UTC))
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        meneja = StaffMember.objects.get(display_name="Meneja")
        run = approve_as_read(shop, date(2026, 10, 1), meneja)
        paid = sorted(Payslip.objects.filter(pay_run=run).values_list("staff__display_name", flat=True))
    assert (run.month, paid) == (date(2026, 10, 1), ["Asha", "Baraka", "Meneja"])

    # A visitor's approval stays for every visitor after them until the reset, as the runbook says (DATA-2's review): a
    # wake-up the same day keeps the shop, its run with it; the next morning's reset wipes the run, a ledger, through
    # the TRUNCATE its no-delete trigger doesn't watch, and October can be approved again.
    assert seed_demo() == Seeded.KEPT
    with shop_context(shop):
        assert PayRun.objects.filter(pk=run.pk).exists()
    assert seed_demo(fresh=True) == Seeded.MADE
    again = the_demo_shop()
    with shop_context(again):
        assert not PayRun.objects.exists()
        meneja = StaffMember.objects.get(display_name="Meneja")
        assert approve_as_read(again, date(2026, 10, 1), meneja).month == date(2026, 10, 1)


def test_seed_demo_first_days_of_a_month_wait_for_decisions(
    from_last_month: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # On a month's first working days, the newest days to decide, counted back from yesterday (DATA-8), fall in the
    # month just over: on Tuesday 1 December, Asha's Monday 30/11 with no Toka, Baraka's Saturday 28/11 in at 09:10 and
    # Asha's Friday 27/11 out at 15:00. November's approval waits for them (pay_run.days_waiting), as Baba's would on
    # 1 December, and goes through once Meneja has decided each, with a ready reason (DEMO_REASONS) (DATA-2).
    stop_the_clock(monkeypatch, datetime(2026, 12, 1, 6, 0, tzinfo=UTC))
    seed_demo(fresh=True)

    shop = the_demo_shop()
    november = date(2026, 11, 1)
    with shop_context(shop):
        meneja = StaffMember.objects.get(display_name="Meneja")
        with pytest.raises(ValidationError) as refused:
            approve_as_read(shop, november, meneja)
        waiting = [day for day in work_out_days(shop, november, date(2026, 11, 30)) if day.review_reason]
        for day in waiting:
            decide_day(day, choice=DayChoice.ON_TIME, reason="forgot_toka", replaces=None, by=meneja)
        run = approve_as_read(shop, november, meneja)
    assert refused.value.code == "pay_run.days_waiting"
    assert refused.value.params is not None and refused.value.params["count"] == 3
    assert sorted((day.date, day.staff.display_name) for day in waiting) == [
        (date(2026, 11, 27), "Asha"),
        (date(2026, 11, 28), "Baraka"),
        (date(2026, 11, 30), "Asha"),
    ]
    assert run.month == november


def test_seed_demo_numbers_every_record_once(three_weeks: None) -> None:
    # A visitor's new laptop starts from the demo shop's change log (SYNC-3): every record it gets names a line, made
    # through the services, and the seed numbers them all once, at the end of its one block (SYNC-15). The demo shop's
    # two sides, their two drawers, its three rules (ATT-2) and its three people: ten lines, from 1; and what it sells
    # (CAT-3), each tag, product, product on a side, tag on a product, selling unit and price, a line each, as the
    # catalog's services record every row from the first (CAT-1), for the laptops' copy (CAT-6); and its goods (DATA-9),
    # each lot and each shelf's total, one line each however many Mondays changed it (STK-2). Then each of
    # the five drawn photos (CAT-8), a line for its product, numbered at the end of its own block, as a photo is set in
    # a transaction of its own (picture_the_products). Then the demo laptop's taps (DATA-8), each numbered as the push
    # numbers any document, at the end of its own (SYNC-4): its line is the tap's posted_seq. No laptop is sent a tap,
    # so the pull skips those lines (apps/sync/pull.py).
    with mock.patch("apps.core.changes.next_numbers", wraps=next_numbers) as numbering:
        seed_demo(fresh=True)

    shop = the_demo_shop()
    catalog = (
        ("tag", Tag),
        ("product", Product),
        ("product_side", ProductSide),
        ("product_tag", ProductTag),
        ("selling_unit", SellingUnit),
        ("price", Price),
        ("batch", Batch),
        ("stock_balance", StockBalance),
    )
    with shop_context(shop):
        taps = {event.pk for event in AttendanceEvent.objects.all()}
        on_sale = {(code, pk) for code, table in catalog for pk in table.objects.values_list("pk", flat=True)}
    assert numbering.call_args_list == [
        mock.call(shop.pk, SequenceName.CHANGE, 10 + len(on_sale)),
        *[mock.call(shop.pk, SequenceName.CHANGE, 1)] * (len(PICTURED) + len(taps)),
    ]
    lines = lines_after(shop, 0)
    assert [number for number, *_ in lines] == list(range(1, 11 + len(on_sale) + len(PICTURED) + len(taps)))
    assert all(op == ChangeOp.UPSERT for *_, op in lines)
    # One line for each record a laptop is sent, and each tap, and none for anything else: the registry's rows
    # (apps/sync/registry.py). Every catalog row the seed makes is among them since CAT-6, so a visitor's laptop holds
    # the demo's whole product list.
    with shop_context(shop):
        sent = {(code, row.pk) for code, entry in REGISTRY.items() for row in entry.rows(shop)}
    assert {(entity, record_id) for _number, entity, record_id, _op in lines} == sent | {
        ("attendance_event", tap) for tap in taps
    }
    assert on_sale == {(code, pk) for code, pk in sent if code in dict(catalog)}


def test_seed_demo_gives_three_weeks_of_taps(three_weeks: None) -> None:
    # The card's first box (DATA-8): the newest three weeks, the test's span (three_weeks), worked out by the book
    # (ATT-10), give each of the demo's people the days the card names, wherever today falls. 21 days hold three
    # Sundays, off, so 18 working days each: Asha late twice, a half day and a day to decide; Baraka late once and
    # absent once; Meneja late once.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        today = shop_today(shop)
        days = work_out_days(shop, today - timedelta(days=21), today - timedelta(days=1))
    kinds = {
        name: Counter(day.status for day in days if day.staff.display_name == name)
        for name in ("Asha", "Baraka", "Meneja")
    }
    assert kinds == {
        "Asha": {
            DayStatus.ON_TIME: 13,
            DayStatus.LATE: 2,
            DayStatus.HALF: 1,
            DayStatus.NEEDS_REVIEW: 2,
            DayStatus.OFF: 3,
        },
        "Baraka": {
            DayStatus.ON_TIME: 15,
            DayStatus.LATE: 1,
            DayStatus.ABSENT: 1,
            DayStatus.NEEDS_REVIEW: 1,
            DayStatus.OFF: 3,
        },
        "Meneja": {DayStatus.ON_TIME: 17, DayStatus.LATE: 1, DayStatus.OFF: 3},
    }
    # Each late day takes its fine: Asha's 08:10 the second, 1,500, the others the first, 500 (DEMO_RULES).
    assert sorted((day.staff.display_name, day.fine) for day in days if day.status == DayStatus.LATE) == [
        ("Asha", Decimal("500.00")),
        ("Asha", Decimal("1500.00")),
        ("Baraka", Decimal("500.00")),
        ("Meneja", Decimal("500.00")),
    ]
    # Three days to decide, on the three latest working days (Jack: A, ATT-6's review), so a visitor who decides one
    # still finds others: Asha out at 15:00 on the third latest, Baraka in at 09:10 on the second, and Asha's Ingia with
    # no Toka on the latest, the day before today, or Saturday when today is Monday.
    first, second, third = services._working_days_back(today)[:3]
    to_decide = sorted((day.date, day.staff.display_name, day.review_reason) for day in days if day.review_reason)
    assert to_decide == [
        (third, "Asha", ReviewReason.LEFT_EARLY),
        (second, "Baraka", ReviewReason.CAME_LATE),
        (first, "Asha", ReviewReason.NO_OUT),
    ]


def test_seed_demo_last_month_has_its_own_days(from_last_month: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # DATA-2's second box (Jack: A): last month is like a real one, so its payslips show every kind of line. On 28
    # November 2026, October's 27 working days, counted from its 1st, a Thursday: Meneja late on Friday 2/10; Asha late
    # on Saturday 3/10, her advance on Tuesday 6/10, her half day on Wednesday 7/10; Baraka absent on Monday 5/10 and
    # late after 08:00 on Thursday 8/10. Every other working day on time, the four Sundays off, none to decide.
    stop_the_clock(monkeypatch, datetime(2026, 11, 28, 6, 0, tzinfo=UTC))
    seed_demo(fresh=True)

    shop = the_demo_shop()
    october = date(2026, 10, 1)
    with shop_context(shop):
        days = work_out_days(shop, october, date(2026, 10, 31))
        pay = {worker.display_name: worker for worker in pay_month(shop, october).workers}
    kinds = {name: Counter(day.status for day in days if day.staff.display_name == name) for name in pay}
    assert kinds == {
        "Asha": {DayStatus.ON_TIME: 25, DayStatus.LATE: 1, DayStatus.HALF: 1, DayStatus.OFF: 4},
        "Baraka": {DayStatus.ON_TIME: 25, DayStatus.LATE: 1, DayStatus.ABSENT: 1, DayStatus.OFF: 4},
        "Meneja": {DayStatus.ON_TIME: 26, DayStatus.LATE: 1, DayStatus.OFF: 4},
    }
    odd = sorted(
        (day.date, day.staff.display_name, day.status, day.fine)
        for day in days
        if day.status not in (DayStatus.ON_TIME, DayStatus.OFF)
    )
    assert odd == [
        (date(2026, 10, 2), "Meneja", DayStatus.LATE, Decimal("500")),
        (date(2026, 10, 3), "Asha", DayStatus.LATE, Decimal("500")),
        (date(2026, 10, 5), "Baraka", DayStatus.ABSENT, Decimal("0")),
        (date(2026, 10, 7), "Asha", DayStatus.HALF, Decimal("0")),
        (date(2026, 10, 8), "Baraka", DayStatus.LATE, Decimal("1500")),
    ]

    def lines(name: str) -> tuple[Any, ...]:
        # A worker's pay as Mishahara lists it: the days, full then half; the fines; the meals; the advances; the total.
        worker = pay[name].pay
        days_paid = [(line.paid_as, line.days, line.each, line.amount) for line in worker.lines]
        return (days_paid, worker.fined_days, worker.fines, worker.meal_days, worker.meals, worker.advances)

    # The meal money, 3,000 a day, handed out each day and taken off the month's pay (WAGE-7): 1,000 each, but 1,500 to
    # each of the two who came on Baraka's absent day; Asha's half day shares it.
    assert lines("Asha") == (
        [(PaidAs.FULL, 26, Decimal("10000"), Decimal("260000")), (PaidAs.HALF, 1, Decimal("5000"), Decimal("5000"))],
        1,
        Decimal("500"),
        27,
        Decimal("27500"),
        Decimal("15000"),
    )
    assert lines("Baraka") == (
        [(PaidAs.FULL, 26, Decimal("10000"), Decimal("260000"))],
        1,
        Decimal("1500"),
        26,
        Decimal("26000"),
        Decimal("0"),
    )
    assert lines("Meneja") == (
        [(PaidAs.FULL, 27, Decimal("15000"), Decimal("405000"))],
        1,
        Decimal("500"),
        27,
        Decimal("27500"),
        Decimal("0"),
    )
    # The days less the fines, the meals and the advances: 260,000 + 5,000 − 500 − 27,500 − 15,000;
    # 260,000 − 1,500 − 26,000; 405,000 − 500 − 27,500.
    assert {name: worker.total for name, worker in pay.items()} == {
        "Asha": Decimal("222000"),
        "Baraka": Decimal("232500"),
        "Meneja": Decimal("377000"),
    }


def test_seed_demo_odd_days_never_meet(from_last_month: None) -> None:
    # A newest odd day counts back from yesterday (OddDay.back), last month's own forward from its 1st
    # (LastMonthDay.place, DATA-2): on a month's first days both fall in last month, and two on one day would leave one
    # unseen, a fine or an absence lost with no test the wiser. Nor may last month's own fall on the forgotten meal
    # money, which all three share on the meal page (meal-money.spec.ts), or on a newest advance. From the dates
    # alone, on every day of three years: a month holds at least 24 working days, and every place is among them.
    for place in [odd.place for person in services.PEOPLE for odd in person.last_month_days]:
        assert 1 <= place <= 24
    for n in range(3 * 366):
        today = date(2026, 1, 1) + timedelta(days=n)
        back = services._working_days_back(today)
        last_month = services._last_months_days(today)
        assert len(last_month) >= 24, today
        newest = {back[odd.back - 1] for person in services.PEOPLE for odd in person.odd_days}
        newest |= {back[services.FORGOTTEN_MEALS_BACK - 1]} | {back[place - 1] for _, place, _ in services.ADVANCES}
        own = {last_month[odd.place - 1] for person in services.PEOPLE for odd in person.last_month_days}
        own |= {last_month[place - 1] for _, place, _ in services.LAST_MONTH_ADVANCES}
        assert not newest & own, today


def test_seed_demo_fills_the_month_page(from_last_month: None) -> None:
    # The card's first box, as the month page reads it (attendance_month, ATT-5), not only the book: the demo's days,
    # from the 1st of last month (DATA-2), fall in two months, and over them each of the three people is listed, by
    # their daily rate, with the card's counts, every other working day on time, and the three days to decide on the
    # three latest working days (DATA-8's review, ATT-6's).
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        today = shop_today(shop)
        months = [first_of_last_month(today), today.replace(day=1)]
        answers = [attendance_month(shop, month) for month in months]
    working = working_days_from(months[0], today)
    kinds = ("on_time", "late", "half", "absent", "needs_review")
    listed = {worker.display_name for answer in answers for worker in answer.workers}
    assert listed == {"Asha", "Baraka", "Meneja"}
    counted = {
        name: [
            sum(getattr(worker, kind) for answer in answers for worker in answer.workers if worker.display_name == name)
            for kind in kinds
        ]
        for name in listed
    }
    # ✓ Ch ½ H !, as the page shows them.
    # The newest days' (DATA-8) and last month's own (DATA-2): Asha late once more and a half day more, Baraka absent
    # once more and late once more, Meneja late once more.
    assert counted == {
        "Asha": [working - 7, 3, 2, 0, 2],
        "Baraka": [working - 5, 2, 0, 2, 1],
        "Meneja": [working - 2, 2, 0, 0, 0],
    }
    # The three days to decide, oldest first, as the list shows them, in one month or across two (ATT-6's review).
    first, second, third = services._working_days_back(today)[:3]
    to_decide = [
        (day.staff.display_name, day.date, day.review_reason) for answer in answers for day in answer.to_decide
    ]
    assert to_decide == [
        ("Asha", third, ReviewReason.LEFT_EARLY),
        ("Baraka", second, ReviewReason.CAME_LATE),
        ("Asha", first, ReviewReason.NO_OUT),
    ]


def test_seed_demo_fills_the_meal_money(three_weeks: None) -> None:
    # WAGE-7's box, as Hela ya chakula reads it (meal_money_days): 3,000 on each working day before today, split among
    # whoever came, but one day nobody typed, which the page calls Haijaandikwa; and today, which waits for a visitor.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        today = shop_today(shop)
        answer = meal_money_days(shop, today - timedelta(days=21), today)
        meneja = StaffMember.objects.get(display_name="Meneja")
        asha = StaffMember.objects.get(display_name="Asha")
        # Meneja may type it, so a visitor can; the sellers may not, as the owner gave them no key.
        assert "meals.record" in effective_permissions(meneja, None)
        assert "meals.record" not in effective_permissions(asha, None)
    days = {day.date: day for day in answer.days}
    back = services._working_days_back(today)
    assert answer.total == Decimal("51000.00")
    # The forgotten day: all three came, and nobody typed its money.
    forgotten = days[back[services.FORGOTTEN_MEALS_BACK - 1]]
    assert (forgotten.amount, forgotten.sharers, forgotten.rows) == (Decimal("0"), 3, [])
    # An ordinary day, 1,000 each; and the latest, when Asha's day waits: 1,500 each, and one to decide.
    ordinary, latest = days[back[6]], days[back[0]]
    assert (ordinary.amount, ordinary.sharers, ordinary.share) == (Decimal("3000"), 3, Decimal("1000"))
    assert (latest.sharers, latest.share, latest.waiting) == (2, Decimal("1500"), 1)
    # Today, a working day: listed, with nothing typed yet.
    if today.weekday() != 6:
        assert (days[today].amount, days[today].over) == (Decimal("0"), False)


def test_the_forgotten_meals_are_an_ordinary_day() -> None:
    # A day somebody was away or waits would show another number of people, and the forgotten day would be about that.
    assert all(odd.back != services.FORGOTTEN_MEALS_BACK for person in services.PEOPLE for odd in person.odd_days)
    assert 1 <= services.FORGOTTEN_MEALS_BACK <= 24


def test_seed_demo_makes_todays_shop_again_without_its_meal_money(
    three_weeks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As for its taps: WAGE-7's deploy finds the demo the older seed made that morning, with no meal money, and makes
    # the shop again at once, so Hela ya chakula has days to show the same day.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(services, "_type_the_meals", lambda *_args: None)
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    assert the_demo_shop() != made
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_keeps_todays_shop_whose_meal_money_a_visitor_changed(three_weeks: None) -> None:
    # A visitor crossed out every row and typed the forgotten day's: the demo wakes with their work in it, as a row
    # crossed out is still there, and what a visitor types is nothing the seed lacks.
    seed_demo(fresh=True)
    made = the_demo_shop()
    with shop_context(made):
        meneja = StaffMember.objects.get(display_name="Meneja")
        for row in MealMoney.objects.all():
            void_meal_money(row, reason="wrong_amount", by=meneja)
        forgotten = services._working_days_back(shop_today(made))[services.FORGOTTEN_MEALS_BACK - 1]
        record_meal_money(made, money_id=uuid.uuid7(), date=forgotten, amount=Decimal("2500"), by=meneja)

    assert seed_demo() == Seeded.KEPT
    assert the_demo_shop() == made


def test_seed_demo_gives_two_advances(three_weeks: None) -> None:
    # WAGE-8's box, as Advansi and the pay read them: Baraka's 30,000 of the latest working day, and Asha's 20,000 of
    # the eighth, each in the month of its own day, and off that month's pay. None of today, which waits for a visitor;
    # and both within the three weeks, on days their jobs had.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        today = shop_today(shop)
        back = services._working_days_back(today)
        meneja, asha, baraka = (StaffMember.objects.get(display_name=name) for name in ("Meneja", "Asha", "Baraka"))
        # Meneja may type one, by his own role, so a visitor can; the sellers may not.
        assert "money.advance" in effective_permissions(meneja, None)
        assert "money.advance" not in effective_permissions(asha, None)
        months = {day.replace(day=1) for day in back}
        rows = [row for month in months for row in advances_month(shop, month, viewer=meneja).rows]
        given = {month: advances_month(shop, month, viewer=meneja).total for month in months}
        taken = {
            month: sum((worker.pay.advances for worker in pay_month(shop, month).workers), Decimal("0"))
            for month in months
        }
        # Whom a visitor may type one for: the two sellers, never Meneja, who is here.
        offered = [worker.display_name for worker in advances_month(shop, today, viewer=meneja).workers]
    assert sorted((row.display_name, row.date, row.amount, row.voided) for row in rows) == [
        ("Asha", back[7], Decimal("20000"), None),
        ("Baraka", back[0], Decimal("30000"), None),
    ]
    assert given == taken
    assert sum(given.values()) == Decimal("50000")
    assert offered == ["Asha", "Baraka"]
    assert baraka.started_on <= back[0] and asha.started_on <= back[7]


def test_seed_demo_makes_todays_shop_again_without_its_advances(
    three_weeks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As for its meal money: WAGE-8's deploy finds the demo the older seed made that morning, with no advance, and makes
    # the shop again at once, so Advansi has lines to show the same day.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(services, "_give_the_advances", lambda *_args: None)
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    assert the_demo_shop() != made
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_keeps_todays_shop_whose_advances_a_visitor_changed(three_weeks: None) -> None:
    # A visitor crossed out both and typed one more: the demo wakes with their work in it.
    seed_demo(fresh=True)
    made = the_demo_shop()
    with shop_context(made):
        meneja, asha = (StaffMember.objects.get(display_name=name) for name in ("Meneja", "Asha"))
        for row in Advance.objects.all():
            void_advance(row, reason="wrong_amount", by=meneja)
        record_advance(asha, advance_id=uuid.uuid7(), date=shop_today(made), amount=Decimal("5000"), by=meneja)

    assert seed_demo() == Seeded.KEPT
    assert the_demo_shop() == made


def test_every_odd_day_falls_in_the_days(from_last_month: None) -> None:
    # Each odd day counts back among the working days before today (OddDay.back): one past them would quietly never
    # happen, and the month page would lose a late day or the day to decide with no test the wiser (DATA-8's review).
    # From the 1st of last month (DATA-2), the demo holds the fewest on a month's 1st after a February of 28 days with
    # four Sundays: 24, on every day of three years; nor may one person have two odd days in one place, as only the
    # first would count. On 28 November 2026: October's 27 and November's 23.
    every_day = [date(2026, 1, 1) + timedelta(days=n) for n in range(3 * 366)]
    fewest = min(len(services._working_days_back(today)) for today in every_day)
    assert fewest == 24
    assert len(services._working_days_back(date(2026, 11, 28))) == 50
    for person in services.PEOPLE:
        places = [odd.back for odd in person.odd_days]
        assert all(1 <= place <= fewest for place in places), person.display_name
        assert len(set(places)) == len(places), person.display_name


def test_seed_demo_taps_are_the_laptops_time(three_weeks: None) -> None:
    # Each tap reaches the server as a laptop's do, through the push (SYNC-4), from the demo's laptop on Dawa, sent at
    # the reset, long after it was made: so the server keeps the laptop's time (device_ok, ATT-1), as no sign says its
    # clock moved, and no photo, as the demo keeps none (ATT-3). The laptop numbers them from 1 with none missing, every
    # line of the answer log but the refused record's says accepted, and no tap is flagged: the three flags to try are
    # about the laptop's own records (CTRL-4, below).
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        laptop = Device.objects.get(name="Laptop ya Dawa", home_side__code="D")
        taps = list(AttendanceEvent.objects.order_by("device_seq"))
        assert {(tap.device_id, tap.time_check, tap.no_photo) for tap in taps} == {
            (laptop.pk, TimeCheck.DEVICE_OK, NoPhoto.DEMO)
        }
        assert all(tap.trusted_time == tap.client_time for tap in taps)
        assert [tap.device_seq for tap in taps] == list(range(1, len(taps) + 1))
        accepted = PushedDocument.objects.filter(status=PushedStatus.ACCEPTED)
        assert {line.document_id for line in accepted} == {tap.pk for tap in taps}
        assert PushedDocument.objects.count() == len(taps) + 1
        assert set(Flag.objects.values_list("kind", flat=True)) == {FlagKind.DEVICE_GAP, FlagKind.INVALID_DOCUMENT}


def test_seed_demo_gives_flags_to_try(three_weeks: None) -> None:
    # Meneja's Tofauti on the demo (CTRL-4): two flags wait, a number missing from the laptop's records, and a record of
    # Asha's the server refused; and one is closed, as its missing record came late, by the system's own note. Each made
    # by the seed's pushes, as a shop's are, and none about a tap's time or its worker, so no visitor finds a day to
    # decide nobody made.
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        dawa = Side.objects.get(code="D")
        flags = {
            (flag.kind, flag.status): (
                flag.side_id,
                None if flag.difference is None else int(flag.difference),
                list(flag.people.values_list("display_name", flat=True)),
                list(FlagNote.objects.filter(flag=flag).values_list("text", "created_by")),
            )
            for flag in Flag.objects.all()
        }
        last_tap = PushedDocument.objects.filter(status=PushedStatus.ACCEPTED).order_by("-device_seq")[0]
        refused = PushedDocument.objects.get(status=PushedStatus.INVALID)
    assert flags == {
        (FlagKind.DEVICE_GAP, FlagStatus.OPEN): (dawa.pk, 1, [], []),
        (FlagKind.INVALID_DOCUMENT, FlagStatus.OPEN): (None, None, ["Asha"], []),
        (FlagKind.DEVICE_GAP, FlagStatus.RESOLVED): (dawa.pk, 1, [], [("flag.device_gap_filled", None)]),
    }
    # The refused record came after the last tap, one number past the missing one, for a type no laptop sends.
    assert refused.reason == "document.type_unknown"
    assert (refused.device_seq, refused.client_time > last_tap.client_time) == (last_tap.device_seq + 2, True)


def test_seed_demo_makes_todays_shop_again_without_its_flags(
    three_weeks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As for its taps: CTRL-4's deploy finds the demo the older seed made that morning, with no flag, and makes the shop
    # again at once, so Tofauti has something to show the same day.
    with monkeypatch.context() as older_seed:
        older_seed.setattr(sending, "_send_a_refused_record", lambda *_args: None)
        seed_demo(fresh=True)
    made = the_demo_shop()

    assert seed_demo() == Seeded.MADE
    assert the_demo_shop() != made
    assert seed_demo() == Seeded.KEPT


def test_seed_demo_keeps_todays_shop_whose_flags_a_visitor_closed(three_weeks: None) -> None:
    # A visitor who closed them all made nothing the seed lacks: the demo wakes with their work in it.
    seed_demo(fresh=True)
    made = the_demo_shop()
    with shop_context(made):
        meneja = StaffMember.objects.get(display_name="Meneja")
        for flag in Flag.objects.filter(status=FlagStatus.OPEN):
            resolve_flag(flag, text="checked_laptop", by=meneja)

    assert seed_demo() == Seeded.KEPT
    assert the_demo_shop() == made


def test_seed_demo_stops_when_its_unknown_record_is_known(three_weeks: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # The refused record is of a type no laptop sends. If a later card's type took that name, the record would be saved,
    # or refused for its shape, and the demo would say something nobody meant: the reset stops, and the demo made before
    # stays.
    seed_demo(fresh=True)
    made = the_demo_shop()
    monkeypatch.setattr(sending, "DEMO_UNKNOWN_TYPE", "clock")

    with pytest.raises(RuntimeError, match="unknown record"):
        seed_demo(fresh=True)
    assert the_demo_shop() == made


def test_seed_demo_reads_its_day_once(three_weeks: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # A reset that runs across midnight in Arusha: the seed asks the shop's day once, as it starts, and every part of
    # the demo is made from that one answer. Asked again later, the first day's taps would have been older than the
    # laptop's last word from the server, or later than the push, and flagged: days to decide nobody made (DATA-8's
    # review). Here the shop's clock turns to the next day after its first answer.
    asked: list[Shop] = []

    def turning_at_midnight(shop: Shop) -> date:
        asked.append(shop)
        return shop_today(shop) + timedelta(days=0 if len(asked) == 1 else 1)

    monkeypatch.setattr(services, "shop_today", turning_at_midnight)
    seed_demo(fresh=True)

    shop = the_demo_shop()
    with shop_context(shop):
        # Only the flags to try (CTRL-4), about the laptop's own records: none about a tap.
        assert set(Flag.objects.values_list("kind", flat=True)) == {FlagKind.DEVICE_GAP, FlagKind.INVALID_DOCUMENT}
        assert set(AttendanceEvent.objects.values_list("time_check", flat=True)) == {TimeCheck.DEVICE_OK}


def test_seed_demo_stops_when_a_tap_is_flagged(three_weeks: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # A flagged tap is accepted (accept, then flag), so the push says nothing more. The demo's taps are the seed's own,
    # timed by a right clock: a flag says the seed is wrong, and would send a visitor a day to decide nobody made. So
    # the reset stops, and the demo made before stays.
    seed_demo(fresh=True)
    made = the_demo_shop()

    def flags(laptop: Device, documents: list[Any], **kwargs: object) -> list[Answer]:
        flag = {"id": "0", "kind": "unverified_time"}
        return [Answer(id=document.id, status=PushedStatus.ACCEPTED, flags=[flag]) for document in documents]

    monkeypatch.setattr(sending, "push", flags)

    with pytest.raises(RuntimeError, match="refused or flagged"):
        seed_demo(fresh=True)
    assert the_demo_shop() == made


def test_seed_demo_stops_when_a_tap_is_refused(three_weeks: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # The push never raises for a tap it refuses: it answers invalid and goes on (03 §6.3). A refused tap is a bug in
    # the seed, so the reset stops, and its one transaction takes the wipe back too: the demo made before stays, never
    # a shop with holes in its weeks (DATA-8's card).
    seed_demo(fresh=True)
    made = the_demo_shop()

    def refuses(laptop: Device, documents: list[Any], **kwargs: object) -> list[Answer]:
        return [Answer(id=document.id, status=PushedStatus.INVALID, code="invalid") for document in documents]

    monkeypatch.setattr(sending, "push", refuses)

    with pytest.raises(RuntimeError, match="refused or flagged"):
        seed_demo(fresh=True)
    assert the_demo_shop() == made
