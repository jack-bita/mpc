"""backend/tests/conftest.py — the two filled shops the tenancy sweep sends its visitor between
(backend/tests/test_tenancy_sweep.py).

The sweep calls every office route as a staff member of shop B and looks for any row of shop A in the
answers. It can only find a leak of rows that exist, so both shops get rows of every table a route shows,
made the way the app makes them, through the services. The checks never change; this file grows instead:
a card that adds a route over a new table gives both shops a row of it here, and the sweep fails, saying
so, while shop A has none; and a card that adds a route needing query parameters gives them here too
(sweep_queries). Each shop has a paired device: a row of the office device list (AUTH-5), and the visitor the sweep
sends to every device route (sweep_device_clients, AUTH-2); dated rules, which the bootstrap sends (SYNC-2); the
days each shop is closed, which the closures route lists (ATT-8); a worker's photo with its file, whose id the sweep
sends the photo routes as shop B (CTRL-3); a worker's pay rate, which the pay rates route lists, asked about shop
A's worker (WAGE-1); a worker paid by the day with their days in the book, whom the month page lists (ATT-5); a flag
about a record a laptop sent, with a note, which *Tofauti* lists (CTRL-4); a day's meal money, with a note, which *Hela
ya chakula* lists (WAGE-7); money given to a worker before payday, with a note, which *Advansi* lists (WAGE-8); and a
product with a tag, a selling unit and today's price, which *Bidhaa* lists (CAT-3). The demo seed (DATA-1) could fill
the shops later.

The sweep knows shop A's rows by their ids, and by the texts and amounts only shop A holds, so that a leak
with no ids, like a report of names and totals, is found too. So give shop A values of its own: names and
amounts no row of shop B holds (B's side is Pembejeo, not a second Dawa), and none that an answer could hold
by itself, like "name", a word every answer has as a key. Words from a field's fixed choices and zero amounts
never count: they are the same in every shop.

The shops and their staff come from backend/conftest.py. Fake data only: the repo is public (03 §10).
"""

import hashlib
import uuid
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import SellingUnit, TagGroup
from apps.catalog.services import (
    StartingSide,
    add_product,
    add_selling_unit,
    add_tag,
    archive_product,
    set_cost,
    set_price,
    set_product_photo,
)
from apps.control.models import AttachmentKind, AttachmentType, FlagKind
from apps.control.services import expect_attachment, explain_flag, raise_flag, receive_attachment_file
from apps.core.permissions import RoleTemplate
from apps.core.settings_registry import ATTENDANCE_ON, CASH_TOLERANCE, LATE_FINE
from apps.core.tenancy import shop_context
from apps.inventory.models import MovementType
from apps.inventory.services import StockLine, find_or_add_batch, post_movements
from apps.people.device_keys import DEVICE_KEY_COOKIE
from apps.people.models import Device, StaffMember, User
from apps.people.services import Outage, add_staff, confirm_pairing, record_outages, set_pin, start_pairing
from apps.sales.tests.helpers import sold_bag
from apps.shops.models import Setting, Shop, Side, StockLocation
from apps.shops.selectors import shop_today
from apps.shops.services import add_closure, add_side
from apps.staffpay.models import (
    Advance,
    AttendanceEvent,
    ClockKind,
    MealMoney,
    NoPhoto,
    PayCorrection,
    PaymentMethod,
    PayRun,
    Payslip,
    PayslipLine,
    PayslipLineKind,
    PayslipPayment,
    TimeCheck,
)
from apps.staffpay.services import set_pay_rate, work_out_days
from apps.sync.models import PushedDocument, PushedStatus

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]


@pytest.fixture
def sweep_shops(
    sweep_sides: tuple[Shop, Shop],
    sweep_device_keys: tuple[str, str],
    sweep_settings: tuple[Shop, Shop],
    sweep_closures: tuple[Shop, Shop],
    sweep_attachments: tuple[Shop, Shop],
    sweep_pay_rates: tuple[Shop, Shop],
    sweep_attendance: tuple[Shop, Shop],
    sweep_flags: tuple[Shop, Shop],
    sweep_meal_money: tuple[Shop, Shop],
    sweep_advances: tuple[Shop, Shop],
    sweep_payslips: tuple[Shop, Shop],
    sweep_corrections: tuple[Shop, Shop],
    sweep_own_days_and_pay: tuple[Shop, Shop],
    sweep_products: tuple[Shop, Shop],
    sweep_sales: tuple[Shop, Shop],
) -> tuple[Shop, Shop]:
    # Shop A, whose rows must never show, and shop B, the visitor's own, each filled with every table below: their
    # sides, a paired device each, which the office device list shows (AUTH-5), with an offline period the health page
    # shows (SYNC-14), dated rules, which the bootstrap sends (SYNC-2), days closed, which the closures route lists
    # (ATT-8), a photo with its file, which the photo routes are asked about (CTRL-3), a worker's pay rate, which the
    # pay rates route lists (WAGE-1), a worker's days in the book, which the month page lists (ATT-5), a flag with its
    # note, which the flags' page lists (CTRL-4), a day's meal money, which Hela ya chakula lists (WAGE-7), money given
    # before payday, which Advansi lists (WAGE-8), and an approved month and a payslip, which the pay's routes show
    # (WAGE-3), with its payment, crossed out through its own route (WAGE-9), and a correction of a worker's pay, which
    # their pay shows (WAGE-10); the visitor's own days and pay, which Siku na malipo yangu shows (WAGE-4); a product
    # with its tag, its selling unit and today's price, which Bidhaa shows (CAT-3); and a sale of it made today, which
    # Mauzo counts (SALE-17).
    return sweep_sides


@pytest.fixture
def sweep_sides(shop_a: Shop, shop_b: Shop, staff_a: StaffMember, staff_b: StaffMember) -> tuple[Shop, Shop]:
    # add_side makes each side with its stock location, its cash drawer and the drawer's link to the side, so four
    # tables at once; the staff members are rows of a fifth. Each write runs inside its own shop, as a service needs
    # (T1).
    with shop_context(shop_a):
        add_side(shop=shop_a, code="D", name="Dawa", by=staff_a)
        add_side(shop=shop_a, code="F", name="Vyakula", by=staff_a)
    with shop_context(shop_b):
        add_side(shop=shop_b, code="P", name="Pembejeo", by=staff_b)
    return shop_a, shop_b


@pytest.fixture
def sweep_settings(sweep_sides: tuple[Shop, Shop]) -> tuple[Shop, Shop]:
    # Each shop's own late fine, and a tolerance for its own first side: rows the bootstrap sends a device (SYNC-2),
    # with amounts only that shop holds. From a day long past, so both stay in force whatever day the tests run.
    # Checked, then saved, as set_setting saves one (SHOP-3), but with no line and on a past day, which the service
    # refuses: the sweep reads the rows, not the log.
    for shop, side_code, fine, tolerance in (
        (sweep_sides[0], "D", "1250.00", "350.00"),
        (sweep_sides[1], "P", "1750.00", "450.00"),
    ):
        with shop_context(shop):
            side = Side.objects.get(code=side_code)
            for key, value, on_side in ((LATE_FINE, fine, None), (CASH_TOLERANCE, tolerance, side)):
                row = Setting(shop=shop, side=on_side, key=key.key, value=value, effective_from=date(2026, 1, 1))
                row.full_clean()
                row.save()
    return sweep_sides


@pytest.fixture
def sweep_closures(sweep_sides: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember) -> tuple[Shop, Shop]:
    # Each shop closes for three days, ten days from now, under a name only that shop holds: the closures route lists
    # those to come (ATT-8), so they show whatever day the tests run. Added the way the app adds them (add_closure), by
    # each shop's own staff member, whose nickname the route shows beside the closure.
    for shop, staff, name in (
        (sweep_sides[0], staff_a, "Msiba wa Mfano"),
        (sweep_sides[1], staff_b, "Sikukuu ya Jirani"),
    ):
        with shop_context(shop):
            first = shop_today(shop) + timedelta(days=10)
            add_closure(shop, first_day=first, last_day=first + timedelta(days=2), name=name, by=staff)
    return sweep_sides


@pytest.fixture
def sweep_attachments(sweep_sides: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember) -> tuple[Shop, Shop]:
    # Each shop's worker has a photo, its row written as its record would bring it (expect_attachment) and its file
    # sent after it (receive_attachment_file), as the laptop does (CTRL-3). The sweep asks the photo routes about shop
    # A's as shop B: the laptop's upload and the office's file, which A's own staff opens first. Each photo is bytes
    # only that shop's has, starting as a JPEG does, so its fingerprint is shop A's mark too. And each worker's job
    # shows it, as one set in the office does (PPL-9), and has a PIN, so A's own laptop reads it first from the workers'
    # photos (PPL-14).
    for shop, staff in ((sweep_sides[0], staff_a), (sweep_sides[1], staff_b)):
        photo = b"\xff\xd8\xff" + f"made-up photo of {staff.display_name}".encode()
        photo_id = uuid.uuid7()
        with shop_context(shop):
            expect_attachment(
                id=photo_id,
                kind=AttachmentKind.STAFF_PHOTO,
                subject=staff,
                content_type=AttachmentType.JPEG,
                size=len(photo),
                sha256=hashlib.sha256(photo).hexdigest(),
                by=staff,
            )
            staff.photo = receive_attachment_file(photo_id, content=photo)
            staff.save(update_fields=["photo"])
            set_pin(staff, "2580", by=None)
    return sweep_sides


@pytest.fixture
def sweep_pay_rates(sweep_sides: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember) -> tuple[Shop, Shop]:
    # Each shop's worker has a daily rate from their first day, of an amount and with a note only that shop holds: the
    # pay rates route lists a worker's (WAGE-1), and the sweep asks it about shop A's worker (sweep_queries), as shop B
    # too. Set the way the app sets one (set_pay_rate), by the system, as the demo's seed sets one.
    for shop, staff, amount, note in (
        (sweep_sides[0], staff_a, "13579", "Kiwango cha Mfano"),
        (sweep_sides[1], staff_b, "24680", "Kiwango cha Jirani"),
    ):
        with shop_context(shop):
            set_pay_rate(staff, daily_rate=Decimal(amount), effective_from=staff.started_on, note=note, by=None)
    return sweep_sides


@pytest.fixture
def sweep_attendance(sweep_sides: tuple[Shop, Shop]) -> tuple[Shop, Shop]:
    # Each shop switched attendance on in January and has a worker paid by the day since 40 days ago, under a nickname
    # only that shop holds: the month page lists them (ATT-5), and the sweep asks it for the month of yesterday
    # (sweep_queries), the last day the book keeps. Their days are worked out here, as the page's first visit would,
    # so shop A has days in the book for the sweep to look for. The switch is saved as set_setting saves a rule, but on
    # a day gone by, which the service refuses, as sweep_settings does; the worker and the rate through the services.
    # And a tap of yesterday's entered in the office, with a reason only that shop holds, which a worker's month shows
    # and the routes that fix taps are asked about (ATT-13): written past add_tap, whose maker would need a key, as
    # the switch is written past its service.
    for shop, name, amount, why in (
        (sweep_sides[0], "Mhudhuriaji Mfano", "11223", "Sababu ya Mfano"),
        (sweep_sides[1], "Mhudhuriaji Jirani", "33221", "Sababu ya Jirani"),
    ):
        with shop_context(shop):
            row = Setting(shop=shop, key=ATTENDANCE_ON.key, value="true", effective_from=date(2026, 1, 1))
            row.full_clean()
            row.save()
            started = shop_today(shop) - timedelta(days=40)
            user = User.objects.create_user(full_name=f"{name} Demo")
            worker = add_staff(shop=shop, user=user, display_name=name, started_on=started, by=None)
            set_pay_rate(worker, daily_rate=Decimal(amount), effective_from=started, by=None)
            yesterday = shop_today(shop) - timedelta(days=1)
            AttendanceEvent.objects.create(
                shop=shop,
                received_at=timezone.now(),
                created_by=worker,
                staff=worker,
                kind=ClockKind.IN,
                trusted_time=datetime.combine(yesterday, time(7, 20), tzinfo=ZoneInfo(shop.timezone)),
                time_check=TimeCheck.ENTERED,
                no_photo=NoPhoto.ENTERED,
                entry_reason=why,
            )
            work_out_days(shop, started, yesterday)
    return sweep_sides


@pytest.fixture
def sweep_meal_money(
    sweep_attendance: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember
) -> tuple[Shop, Shop]:
    # Each shop's meal money of yesterday, of an amount and with a note only that shop holds (WAGE-7): the sweep asks
    # for it as shop B (sweep_queries), and sends shop A's row to be crossed out. Written past record_meal_money, whose
    # maker would need the key, and yesterday may be a Sunday, which it refuses. And one crossed out, with a reason only
    # that shop holds.
    for shop, staff, amount, note, why in (
        (sweep_attendance[0], staff_a, "14793", "Chakula cha Mfano", "Kosa la Mfano"),
        (sweep_attendance[1], staff_b, "39741", "Chakula cha Jirani", "Kosa la Jirani"),
    ):
        with shop_context(shop):
            yesterday = shop_today(shop) - timedelta(days=1)
            facts = {"shop": shop, "date": yesterday, "amount": Decimal(amount), "created_by": staff}
            MealMoney.objects.create(note=note, **facts)
            crossed = {"voided_at": timezone.now(), "voided_by": staff, "void_reason": why}
            MealMoney.objects.create(**facts, **crossed)
    return sweep_attendance


@pytest.fixture
def sweep_advances(
    sweep_attendance: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember
) -> tuple[Shop, Shop]:
    # Money given yesterday to each shop's worker paid by the day (sweep_attendance), of an amount and with a note only
    # that shop holds (WAGE-8): the sweep asks for it as shop B (sweep_queries), and sends shop A's row to be read and
    # to be crossed out. Written past record_advance, whose maker would need the key. And one crossed out, with a reason
    # only that shop holds.
    for shop, staff, name, amount, note, why in (
        (sweep_attendance[0], staff_a, "Mhudhuriaji Mfano", "15937", "Advansi ya Mfano", "Kosa la advansi Mfano"),
        (sweep_attendance[1], staff_b, "Mhudhuriaji Jirani", "73951", "Advansi ya Jirani", "Kosa la advansi Jirani"),
    ):
        with shop_context(shop):
            yesterday = shop_today(shop) - timedelta(days=1)
            worker = StaffMember.objects.get(display_name=name)
            facts = {
                "shop": shop,
                "staff": worker,
                "date": yesterday,
                "amount": Decimal(amount),
                "created_by": staff,
            }
            Advance.objects.create(note=note, **facts)
            crossed = {"voided_at": timezone.now(), "voided_by": staff, "void_reason": why}
            Advance.objects.create(**facts, **crossed)
    return sweep_attendance


@pytest.fixture
def sweep_payslips(
    sweep_attendance: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember
) -> tuple[Shop, Shop]:
    # Each shop's worker paid by the day (sweep_attendance) with a payslip of yesterday's month, of a total only that
    # shop holds (WAGE-3): the pay's routes show it as it was kept, with its payment (WAGE-9). With no run, as one
    # approved alone, so the month stays open and the rest of it is worked out beside it, as every month's draft is. And
    # the approval of a month long gone, so both tables hold a row of each shop. Written past the services, whose maker
    # would need the keys.
    for shop, staff, name, total, reference in (
        (sweep_attendance[0], staff_a, "Mhudhuriaji Mfano", "18391", "MFANO7Q2K9"),
        (sweep_attendance[1], staff_b, "Mhudhuriaji Jirani", "93181", "JIRANI3X8W"),
    ):
        with shop_context(shop):
            month = (shop_today(shop) - timedelta(days=1)).replace(day=1)
            worker = StaffMember.objects.get(display_name=name)
            slip = Payslip.objects.create(shop=shop, staff=worker, month=month, total=Decimal(total), created_by=staff)
            PayslipLine.objects.create(
                shop=shop,
                payslip=slip,
                position=1,
                kind=PayslipLineKind.FULL,
                days=1,
                each=Decimal(total),
                amount=Decimal(total),
                created_by=staff,
            )
            PayRun.objects.create(shop=shop, month=month.replace(year=month.year - 2), created_by=staff)
            # Handed out by M-Pesa (WAGE-9), with a number only that shop holds, which the pay's routes show beside the
            # payslip; and the sweep sends shop A's to be crossed out.
            PayslipPayment.objects.create(
                shop=shop,
                payslip=slip,
                staff=worker,
                amount=Decimal(total),
                method=PaymentMethod.MOBILE_MONEY,
                reference=reference,
                created_by=staff,
            )
    return sweep_attendance


@pytest.fixture
def sweep_corrections(
    sweep_attendance: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember
) -> tuple[Shop, Shop]:
    # A correction of the pay of each shop's worker paid by the day (sweep_attendance), in yesterday's month, still
    # open, of an amount and with a reason only that shop holds (WAGE-10): a worker's pay lists it, and the sweep sends
    # shop A's to be crossed out. Written past record_correction, whose maker would need the keys. And one crossed out,
    # with a reason only that shop holds.
    for shop, staff, name, amount, reason, why in (
        (sweep_attendance[0], staff_a, "Mhudhuriaji Mfano", "27193", "Marekebisho ya Mfano", "Kosa la Mfano"),
        (sweep_attendance[1], staff_b, "Mhudhuriaji Jirani", "-61729", "Marekebisho ya Jirani", "Kosa la Jirani"),
    ):
        with shop_context(shop):
            month = (shop_today(shop) - timedelta(days=1)).replace(day=1)
            worker = StaffMember.objects.get(display_name=name)
            facts = {"shop": shop, "staff": worker, "month": month, "amount": Decimal(amount), "created_by": staff}
            PayCorrection.objects.create(reason=reason, **facts)
            crossed = {"voided_at": timezone.now(), "voided_by": staff, "void_reason": why}
            PayCorrection.objects.create(reason=reason, **facts, **crossed)
    return sweep_attendance


@pytest.fixture
def sweep_device_keys(
    sweep_sides: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember, give_role: GiveRole
) -> tuple[str, str]:
    # One paired device in each sweep shop: a row the office device list shows (AUTH-5), and the key of a browser the
    # sweep sends to every device route (sweep_device_clients, AUTH-2). Paired the way the app pairs one: the device
    # asks (start_pairing), and the shop's owner confirms its code on a side of the shop. Each device's name is its
    # shop's alone, so a route that showed shop A's device to shop B's would be caught by the name too, beside its id.
    # Each device also reported an offline period an hour ago, which the health page shows (SYNC-14): rows of a
    # second table on the device routes, its ids shop A's alone.
    shop_a, shop_b = sweep_sides
    keys = []
    for owner, shop, side_code, name in (
        (staff_a, shop_a, "D", "Laptop ya Mfano"),
        (staff_b, shop_b, "P", "Simu ya Jingine"),
    ):
        give_role(owner, RoleTemplate.OWNER, None)
        asked = start_pairing()
        with shop_context(shop):
            device = confirm_pairing(
                asked.request.code, name=name, home_side=Side.objects.get(code=side_code), by=owner
            )
            went = timezone.now() - timedelta(hours=1)
            record_outages(device, [Outage(id=uuid.uuid7(), started_at=went, ended_at=went + timedelta(minutes=10))])
        keys.append(asked.key)
    return keys[0], keys[1]


@pytest.fixture
def sweep_flags(
    sweep_sides: tuple[Shop, Shop],
    sweep_device_keys: tuple[str, str],
    staff_a: StaffMember,
    staff_b: StaffMember,
) -> tuple[Shop, Shop]:
    # Each shop's laptop (sweep_device_keys) sent a record the server flagged, naming its worker, who said why in words
    # only that shop holds: *Tofauti* lists it, behind flag.review, which each shop's owner holds (CTRL-4). The record's
    # line is written past the push, whose own checks are its own to test; the flag and its note, through the services.
    for shop, staff, words in (
        (sweep_sides[0], staff_a, "Maelezo ya Mfano"),
        (sweep_sides[1], staff_b, "Maelezo ya Jirani"),
    ):
        with shop_context(shop):
            laptop = Device.objects.get()
            now = timezone.now()
            line = PushedDocument.objects.create(
                shop=shop,
                device=laptop,
                device_seq=1,
                client_time=now,
                received_at=now,
                document_id=uuid.uuid7(),
                type="clock",
                schema_version=2,
                status=PushedStatus.ACCEPTED,
                created_by=staff,
            )
            flag = raise_flag(
                kind=FlagKind.SUSPENDED_STAFF_ACTIVITY, subject=line, people=[staff], side=laptop.home_side, by=None
            )
            explain_flag(flag, text=words, by=staff)
    return sweep_sides


@pytest.fixture
def sweep_products(sweep_sides: tuple[Shop, Shop]) -> tuple[Shop, Shop]:
    # Each shop sells one product on its first side, tagged, with a selling unit and today's price, every word and
    # amount its own: Bidhaa lists it (CAT-3). Shop B's visitor holds every key there, so sees every side of shop B,
    # and must never see shop A's product, its words, its unit's name or its price. Through the services, as the
    # system. The lists of words (other names, synonyms) are no leak marks (texts_of reads plain texts only): the
    # name, the unit's name and the price are. And one stopped product each, for Zisizouzwa tena (CAT-9), whose name
    # and reason are marks too.
    for shop, name, tag, sold_as, retail, gone, why in (
        (
            sweep_sides[0],
            "Josho la Mfano",
            "Kupe wa Mfano",
            "Chupa ya Mfano",
            "12345",
            "Unga wa Mfano",
            "Sababu ya Mfano",
        ),
        (
            sweep_sides[1],
            "Mbolea ya Jirani",
            "Udongo wa Jirani",
            "Mfuko wa Jirani",
            "54321",
            "Unga wa Jirani",
            "Sababu ya Jirani",
        ),
    ):
        with shop_context(shop):
            side = Side.objects.order_by("code").first()
            assert side is not None
            carried = add_tag(shop, tag_id=uuid.uuid7(), group=TagGroup.USE, name=tag, by=None)
            item = add_product(
                shop,
                product_id=uuid.uuid7(),
                name=name,
                base_unit="L",
                sides=[StartingSide(side)],
                tags=[carried],
                by=None,
            )
            unit = add_selling_unit(
                item,
                unit_id=uuid.uuid7(),
                name=sold_as,
                word_one="chupa",
                word_many="chupa",
                factor=Decimal(1),
                by=None,
            )
            set_price(unit, price_id=uuid.uuid7(), retail=Decimal(retail), effective_from=shop_today(shop), by=None)
            # And its buying price (CAT-5), one shilling under its price, so each shop's is its own: the sweep reads
            # Historia ya bei's buying prices as A's owner, and asks for them about A's product as shop B.
            set_cost(item, cost_id=uuid.uuid7(), cost=Decimal(retail) - 1, effective_from=shop_today(shop), by=None)
            stopped = add_product(
                shop, product_id=uuid.uuid7(), name=gone, base_unit="kg", sides=[StartingSide(side)], by=None
            )
            # Each product shows a photo (CAT-8), set before the stop, as a stopped one's page still shows it: the sweep
            # opens it through the product's own route as A's staff, and asks for it about A's products as shop B. The
            # bytes are no leak mark (texts_of reads texts only), but the route must answer B as for an id no shop has.
            for photographed in (item, stopped):
                set_product_photo(
                    photographed,
                    photo_id=uuid.uuid7(),
                    instead_of=None,
                    content=b"\xff\xd8\xff" + f"made-up photo of {photographed.name}".encode(),
                    by=None,
                )
            archive_product(stopped, version=stopped.version, reason=why, by=None)
            # And stock (STK-2): a drug with a lot of the shop's own, and its total on the side's shelf, which the
            # laptops of the shop pull. The lot's number, its buying cost and the total are marks: shop B's laptop must
            # never get shop A's. The lot ends within the 90 days of the list of what expires soon (STK-11), which would
            # show nothing of a later one to anyone, and prove nothing.
            drug = add_product(
                shop,
                product_id=uuid.uuid7(),
                name=f"Dawa ya {name}",
                base_unit="L",
                sides=[StartingSide(side)],
                tracks_batches=True,
                by=None,
            )
            lot = find_or_add_batch(
                drug,
                lot_number=f"LOT-{name.split()[-1].upper()}",
                expiry_date=shop_today(shop) + timedelta(days=30),
                received_at=timezone.now(),
                by=None,
                unit_cost=Decimal(retail) - 2,
            )
            post_movements(
                type=MovementType.RECEIPT,
                lines=[
                    StockLine(StockLocation.objects.get(side=side, is_default=True), drug, Decimal(retail[:2]), lot)
                ],
                source_type="test_document",
                source_id=uuid.uuid7(),
                occurred_at=timezone.now(),
                by=None,
            )
    return sweep_sides


@pytest.fixture
def sweep_sales(
    sweep_products: tuple[Shop, Shop], sweep_device_keys: tuple[str, str], staff_a: StaffMember, staff_b: StaffMember
) -> tuple[Shop, Shop]:
    # Each shop sold one of its product today, on its first side, from its own laptop, at a price of its own: Mauzo's
    # totals add it up (SALE-17). Shop B's owner must never see shop A's side beside a sum, nor the sum. The price isn't
    # the list's of sweep_products, so a leak is told apart from a leak of the price list.
    for shop, seller, product, number, price in (
        (sweep_products[0], staff_a, "Josho la Mfano", "D1-7001", "13579"),
        (sweep_products[1], staff_b, "Mbolea ya Jirani", "P1-8001", "97531"),
    ):
        with shop_context(shop):
            side = Side.objects.order_by("code").first()
            assert side is not None
            laptop = Device.objects.get(home_side=side)
            unit = SellingUnit.objects.get(product__name=product)
        sold_bag(side, laptop, seller, number=number, bag=unit, price=price, at=timezone.now())
    return sweep_products


@pytest.fixture
def sweep_device_clients(sweep_device_keys: tuple[str, str]) -> tuple[APIClient, APIClient]:
    # The browsers that hold the two devices' keys: the visitors the sweep sends to every device route (AUTH-2).
    clients = []
    for key in sweep_device_keys:
        client = APIClient()
        client.cookies[DEVICE_KEY_COOKIE] = key
        clients.append(client)
    return clients[0], clients[1]


@pytest.fixture
def sweep_own_days_and_pay(
    sweep_attendance: tuple[Shop, Shop], staff_a: StaffMember, staff_b: StaffMember
) -> tuple[Shop, Shop]:
    # The sweep's own look is made as each shop's staff member, and Siku na malipo yangu reads only the job a login
    # names (WAGE-4): so each shop's staff member gets, in their own month, this month, a tap of today entered in the
    # office, and a correction of their pay, each with a reason only that shop holds, for the routes to show. Entered
    # and typed by the shop's worker paid by the day (sweep_attendance), as nobody adds their own tap or corrects their
    # own pay. At one minute past midnight, the day's first minute: ahead of the clock only while the sweep runs in
    # that one minute, which no route minds, as none reads a tap's time against the clock. Written past add_tap and
    # record_correction, whose makers would need the keys.
    for shop, staff, name, why, amount, reason in (
        (
            sweep_attendance[0],
            staff_a,
            "Mhudhuriaji Mfano",
            "Sababu yangu ya Mfano",
            "31427",
            "Marekebisho yangu ya Mfano",
        ),
        (
            sweep_attendance[1],
            staff_b,
            "Mhudhuriaji Jirani",
            "Sababu yangu ya Jirani",
            "-72413",
            "Marekebisho yangu ya Jirani",
        ),
    ):
        with shop_context(shop):
            today = shop_today(shop)
            maker = StaffMember.objects.get(display_name=name)
            AttendanceEvent.objects.create(
                shop=shop,
                received_at=timezone.now(),
                created_by=maker,
                staff=staff,
                kind=ClockKind.IN,
                trusted_time=datetime.combine(today, time(0, 1), tzinfo=ZoneInfo(shop.timezone)),
                time_check=TimeCheck.ENTERED,
                no_photo=NoPhoto.ENTERED,
                entry_reason=why,
            )
            PayCorrection.objects.create(
                shop=shop,
                staff=staff,
                month=today.replace(day=1),
                amount=Decimal(amount),
                reason=reason,
                created_by=maker,
            )
    return sweep_attendance


@pytest.fixture
def sweep_queries(shop_a: Shop, staff_a: StaffMember, sweep_sides: tuple[Shop, Shop]) -> dict[str, dict[str, str]]:
    # The query parameters a GET route can't answer without, by the route's name. They must be ones under which
    # shop A's rows show: a day's report asks for the day the rows above are made on, the test's today, as in
    # {"daily-report-list": {"date": str(timezone.localdate())}}, never a fixed date, which would show nothing to
    # either shop. Without them such a route answers 400; with ones that show nothing, even shop A's own staff
    # sees nothing; either way the sweep fails and points here. The pay rates route names its worker (WAGE-1): shop
    # A's, whose rate sweep_pay_rates sets, so shop B is asked about another shop's worker by their real id. The month
    # page names its month (ATT-5): yesterday's, as the book keeps no day before it is over, so on the 1st this
    # month would list nobody. A worker's month names its month the same way (ATT-12); its worker is in the address,
    # each of shop A's in turn, as for any route of one row. The meal money names its days (WAGE-7): yesterday's, which
    # sweep_meal_money types. The pay names its month as the attendance does (WAGE-2), and so do the advances (WAGE-8).
    # A worker's own days and pay name this month, as below (WAGE-4). Mauzo's totals and its day's list name today, when
    # sweep_sales sold (SALE-17). Mzigo names a side (STK-10): shop A's first, whose shelf sweep_products fills.
    with shop_context(shop_a):
        first_side = Side.objects.order_by("code").values_list("pk", flat=True)[0]
    yesterday = shop_today(shop_a) - timedelta(days=1)
    return {
        "pay-rate-list": {"staff": str(staff_a.pk)},
        "attendance-month-list": {"month": yesterday.strftime("%Y-%m")},
        "attendance-worker-detail": {"month": yesterday.strftime("%Y-%m")},
        "meal-money-list": {"first": yesterday.isoformat(), "last": yesterday.isoformat()},
        "advance-list": {"month": yesterday.strftime("%Y-%m")},
        "pay-list": {"month": yesterday.strftime("%Y-%m")},
        "pay-detail": {"month": yesterday.strftime("%Y-%m")},
        # A worker's own days and pay (WAGE-4) name this month: the sweep's own look is made as staff_a, whose job
        # starts today, and a month before it is refused (mine.before_job), on the 1st too.
        "mine-attendance": {"month": shop_today(shop_a).strftime("%Y-%m")},
        "mine-pay": {"month": shop_today(shop_a).strftime("%Y-%m")},
        "sale-totals-list": {"first": shop_today(shop_a).isoformat(), "last": shop_today(shop_a).isoformat()},
        "sale-list": {"day": shop_today(shop_a).isoformat()},
        "stock-list": {"side": str(first_side)},
    }
