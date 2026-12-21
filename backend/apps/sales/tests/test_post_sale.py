"""apps/sales/tests/test_post_sale.py — a cash sale kept by post_sale, all of it or none (02 §9, 03 §5.5, SALE-2).

The shop's story (E2, paid in full): on shop A's side (side_a), Asha (staff_a) sells a bag of pumba agreed at 61,000
(list 65,000, floor 60,000) and 0.35 kg loose at 1,310 (list 1,400 a kilo, no floor): 0.35 × 1,310 = 458.5, so 459. The
total is 61,459; she takes it in cash into the side's drawer, on the laptop device_a, at 10:14 in Arusha. The server
keeps one sale, two lines, one payment and one allocation, each test inside `shop_context(shop_a)`, as a visit does.
The card's story sells on Vyakula (V1-0012); the tests' side is the fixture's Dawa side, so its receipt is D1-0012.
"""

import datetime as dt
import uuid
from dataclasses import replace
from decimal import Context, Decimal, localcontext

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.catalog.models import CostSource, ProductCost, SellingUnit
from apps.catalog.services import NewUnit, StartingSide, add_product_with_units
from apps.core.tenancy import ShopMismatch, shop_context
from apps.inventory.models import Batch, MovementType, StockBalance, StockMovement
from apps.inventory.services import find_or_add_batch
from apps.money.models import Payment, PaymentMethod
from apps.people.models import Device, StaffMember
from apps.sales.models import PaymentAllocation, PriceTier, Sale, SaleLine, SaleStatus
from apps.sales.services import CashTaken, FromTheCounter, NewLine, post_sale
from apps.shops.models import PaymentAccount, PaymentAccountKind, PaymentAccountSide, Side, StockLocation
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): a made-up sale at a made-up time.
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)  # 10:14 in Arusha (UTC+3)
ONE = Decimal("1")


def _pumba(
    side: Side, name: str = "Pumba ya mahindi", *, tracks_batches: bool = False
) -> tuple[SellingUnit, SellingUnit]:
    # Pumba by the bag (50 kg, 65,000, floor 60,000) and by the kilo (1 kg, 1,400, weighed, no floor), as E2 lists it.
    with shop_context(side.shop_id):
        product = add_product_with_units(
            side.shop,
            product_id=uuid.uuid7(),
            name=name,
            base_unit="kg",
            sides=[StartingSide(side)],
            units=[
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Mfuko 50 kg",
                    word_one="mfuko",
                    word_many="mifuko",
                    factor=Decimal("50"),
                    retail=Decimal("65000"),
                    floor=Decimal("60000"),
                ),
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Kilo",
                    word_one="kilo",
                    word_many="kilo",
                    factor=Decimal("1"),
                    retail=Decimal("1400"),
                    is_weighed=True,
                ),
            ],
            by=None,
            tracks_batches=tracks_batches,
        )
        units = {unit.name: unit for unit in SellingUnit.objects.filter(product=product)}
        return units["Mfuko 50 kg"], units["Kilo"]


@pytest.fixture
def pumba(side_a: Side) -> tuple[SellingUnit, SellingUnit]:
    return _pumba(side_a)


def _drawer(side: Side) -> PaymentAccount:
    # The side's own cash drawer, which add_side made with it (SHOP-2).
    with shop_context(side.shop_id):
        return PaymentAccountSide.objects.get(side=side, account__kind=PaymentAccountKind.CASH_DRAWER).account


def _story_lines(bag: SellingUnit, kilo: SellingUnit) -> list[NewLine]:
    return [
        NewLine(
            line_id=uuid.uuid7(),
            product=bag.product,
            selling_unit=bag,
            quantity=Decimal("1"),
            list_price=Decimal("65000"),
            floor_price=Decimal("60000"),
            unit_price=Decimal("61000"),
            line_total=Decimal("61000"),
        ),
        NewLine(
            line_id=uuid.uuid7(),
            product=kilo.product,
            selling_unit=kilo,
            quantity=Decimal("0.35"),
            list_price=Decimal("1400"),
            floor_price=None,
            unit_price=Decimal("1310"),
            line_total=Decimal("459"),
        ),
    ]


def _post(
    side: Side,
    device: Device,
    by: StaffMember,
    lines: list[NewLine],
    *,
    sale_id: uuid.UUID | None = None,
    payment_id: uuid.UUID | None = None,
    amount: Decimal = Decimal("61459"),
    occurred_at: dt.datetime = AT_10_14,
) -> Sale:
    # post_sale as SALE-15's saving code will call it: the laptop's ids, its number and its facts.
    with shop_context(side.shop_id):
        return post_sale(
            sale_id=sale_id or uuid.uuid7(),
            side=side,
            number="D1-0012",
            counter=FromTheCounter(device=device, device_seq=12, client_time=occurred_at, received_at=occurred_at),
            lines=lines,
            step=ONE,
            cash=CashTaken(payment_id=payment_id or uuid.uuid7(), account=_drawer(side), amount=amount),
            occurred_at=occurred_at,
            by=by,
        )


def _counts(shop_id: uuid.UUID) -> tuple[int, int, int, int]:
    with shop_context(shop_id):
        return (
            Sale.objects.count(),
            SaleLine.objects.count(),
            Payment.objects.count(),
            PaymentAllocation.objects.count(),
        )


# --- the story --------------------------------------------------------------------------------------------------------


def test_e2_cash_sale_kept(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    bag, kilo = pumba
    sale = _post(side_a, device_a, staff_a, _story_lines(bag, kilo))
    with shop_context(side_a.shop_id):
        sale = Sale.objects.get(pk=sale.pk)
        # The sale: completed in one tap, its step copied, list 65,000 + 490 = 65,490, 4,000 + 31 off, 61,459 paid.
        assert (sale.status, sale.price_tier, sale.number) == (SaleStatus.COMPLETED, PriceTier.RETAIL, "D1-0012")
        assert (sale.device_id, sale.device_seq, sale.created_by_id) == (device_a.pk, 12, staff_a.pk)
        assert sale.rounding_step == ONE
        totals = (sale.list_total, sale.discount_total, sale.total, sale.paid, sale.credit)
        assert totals == (Decimal("65490"), Decimal("4031"), Decimal("61459"), Decimal("61459"), Decimal("0"))
        assert (sale.confirmed_by_id, sale.confirmed_at) == (staff_a.pk, AT_10_14)
        assert (sale.handed_over_by_id, sale.handed_over_at) == (staff_a.pk, AT_10_14)
        assert (sale.occurred_at, sale.business_date) == (AT_10_14, dt.date(2026, 12, 19))
        # The lines, in the order sold, each with what it was sold with and the server's sums (SALE-1).
        first, second = SaleLine.objects.filter(sale=sale).order_by("id")
        assert (first.selling_unit_id, first.product_id) == (bag.pk, bag.product_id)
        assert (first.quantity, first.factor, first.base_qty) == (ONE, Decimal("50"), Decimal("50"))
        assert (first.list_price, first.floor_price, first.unit_price) == (
            Decimal("65000"),
            Decimal("60000"),
            Decimal("61000"),
        )
        assert (first.list_amount, first.line_total, first.discount) == (
            Decimal("65000"),
            Decimal("61000"),
            Decimal("4000"),
        )
        assert (second.quantity, second.factor, second.base_qty) == (Decimal("0.35"), ONE, Decimal("0.35"))
        assert second.floor_price is None
        assert (second.list_amount, second.line_total, second.discount) == (
            Decimal("490"),
            Decimal("459"),
            Decimal("31"),
        )
        # The cash, into the side's drawer, taken by Asha at 10:14; and the link saying it paid this sale.
        payment = Payment.objects.get()
        assert (payment.side_id, payment.account_id, payment.method) == (
            side_a.pk,
            _drawer(side_a).pk,
            PaymentMethod.CASH,
        )
        assert (payment.amount, payment.received_by_id, payment.received_at) == (Decimal("61459"), staff_a.pk, AT_10_14)
        allocation = PaymentAllocation.objects.get()
        assert (allocation.payment_id, allocation.sale_id, allocation.amount) == (payment.pk, sale.pk, Decimal("61459"))


def test_agreed_line_totals_kept(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 03 §5.5, Jack (SALE-15): B. The laptop made the kilo line 460, where the server makes 459, and Asha took 61,460.
    # The sale keeps the laptop's numbers, what the customer agreed and paid: the line's 460, its discount the list
    # amount's 490 less that, the sale's totals the sum of its lines, so the sale and the drawer agree. The server's own
    # 459 goes on SALE-15's total_mismatch flag, not here.
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[1] = replace(lines[1], line_total=Decimal("460"))
    sale = _post(side_a, device_a, staff_a, lines, amount=Decimal("61460"))
    with shop_context(side_a.shop_id):
        sale = Sale.objects.get(pk=sale.pk)
        totals = (sale.list_total, sale.discount_total, sale.total, sale.paid, sale.credit)
        assert totals == (Decimal("65490"), Decimal("4030"), Decimal("61460"), Decimal("61460"), Decimal("0"))
        kilo_line = SaleLine.objects.get(sale=sale, selling_unit=kilo)
        assert (kilo_line.list_amount, kilo_line.line_total, kilo_line.discount) == (
            Decimal("490"),
            Decimal("460"),
            Decimal("30"),
        )
        assert Payment.objects.get().amount == Decimal("61460")


def test_agreed_line_total_not_whole_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The laptop's line total is money: whole shillings, never below 0, a Decimal. A total with cents, or one below
    # 0, is a bug in the laptop's code, refused beside its line's box with the other price codes.
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[0] = replace(lines[0], line_total=Decimal("61000.50"))
    lines[1] = replace(lines[1], line_total=Decimal("-459"))
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines)
    assert _codes(refused.value) == {
        "lines.0.line_total": ["sale.price_invalid"],
        "lines.1.line_total": ["sale.price_invalid"],
    }
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_business_date_is_the_shops_day(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 02 §1: a sale at 00:30 in Arusha on 20 Dec is still 19 Dec in UTC; it belongs to the shop's 20 Dec, its drawer's
    # day, not the server's.
    just_after_midnight = dt.datetime(2026, 12, 19, 21, 30, tzinfo=dt.UTC)
    sale = _post(side_a, device_a, staff_a, _story_lines(*pumba), occurred_at=just_after_midnight)
    assert sale.business_date == dt.date(2026, 12, 20)


# --- kept once --------------------------------------------------------------------------------------------------------


def test_posted_twice_kept_once(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 03 §5.5: the sale's id is the laptop's, so the same sale posted again clashes on it before anything else is
    # written: one sale, two lines, one payment, one allocation, two stock lines, never two of each. Posted again with
    # a payment id of its own, so the sale's id alone must stop it, not the payment's clash (the review): without the
    # sale's own guard, its save would overwrite the first and post its cash and its stock a second time.
    sale_id = uuid.uuid7()
    _post(side_a, device_a, staff_a, _story_lines(*pumba), sale_id=sale_id)
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, _story_lines(*pumba), sale_id=sale_id)
    assert _codes(refused.value) == {"id": ["unique"]}
    assert _counts(side_a.shop_id) == (1, 2, 1, 1)
    with shop_context(side_a.shop_id):
        assert StockMovement.objects.count() == 2


# --- refused, with a code ---------------------------------------------------------------------------------------------


def _codes(refusal: ValidationError) -> dict[str, list[str | None]]:
    return {field: [error.code for error in errors] for field, errors in refusal.error_dict.items()}


def test_no_lines_refused(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # A sale of nothing is a bug in the laptop's code: nothing is kept, not even the cash.
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, [])
    assert _codes(refused.value) == {"lines": ["sale.no_lines"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_paid_must_equal_total(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Cash only until DEBT-5: the money taken is the whole total, never less (that would be credit) nor more (that
    # would be change, MONEY-4).
    for amount in (Decimal("60000"), Decimal("62000")):
        with pytest.raises(ValidationError) as refused:
            _post(side_a, device_a, staff_a, _story_lines(*pumba), amount=amount)
        assert _codes(refused.value) == {"cash": ["sale.paid_not_total"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_unit_of_another_product_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A line names its product and its selling unit, as the laptop sends both: a unit of another product (pumba ya
    # ngano's line sold by pumba ya mahindi's kilo) would take the wrong stock at the wrong size.
    bag, kilo = pumba
    other_bag, _ = _pumba(side_a, name="Pumba ya ngano")
    lines = _story_lines(bag, kilo)
    lines[1] = replace(lines[1], product=other_bag.product)
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines)
    assert _codes(refused.value) == {"lines.1.product": ["sale.unit_not_of_product"]}


def test_numbers_that_dont_fit_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A quantity of 0 or with four places, and a price with cents or below 0: each refused beside its line and box, all
    # together, never rounded (ADR-0024).
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[0] = replace(lines[0], quantity=Decimal("0"), unit_price=Decimal("61000.50"))
    lines[1] = replace(lines[1], quantity=Decimal("0.3505"), list_price=Decimal("-1"))
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines)
    assert _codes(refused.value) == {
        "lines.0.quantity": ["sale.quantity_invalid"],
        "lines.0.unit_price": ["sale.price_invalid"],
        "lines.1.quantity": ["sale.quantity_invalid"],
        "lines.1.list_price": ["sale.price_invalid"],
    }


def test_floor_above_the_list_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # P2: floor ≤ list, always, in the price rows (CAT-2). A laptop that copied a floor above its list price has a bug:
    # refused beside the floor, never a server error from the price check, which would make the push answer `retry` and
    # the laptop send the same sale for ever (SALE-15).
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[0] = replace(lines[0], floor_price=Decimal("70000"))
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines)
    assert _codes(refused.value) == {"lines.0.floor_price": ["sale.price_invalid"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_amounts_too_big_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 20,000,000 kg fits a quantity's column, and 65,000 a price's, but their product, 1.3 million million, fits no
    # money column: refused beside its line with a sale's code, never a server error, which the push would answer with
    # `retry`, and the laptop would send the same sale for ever (SALE-15's review).
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[1] = replace(lines[1], quantity=Decimal("20000000"), list_price=Decimal("65000"))
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines)
    assert _codes(refused.value) == {"lines.1": ["sale.amount_too_big"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_sale_total_too_big_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Each line's list amount fits (9,230,769 bags × 65,000 = 599,999,985,000), but the server's two of them together
    # don't. The laptop's agreed totals are small, so only the server's own sums can't be kept, which SALE-15 compares
    # after posting: refused up front, beside the lines, so that comparison can never fail.
    bag, kilo = pumba
    many = replace(_story_lines(bag, kilo)[0], quantity=Decimal("9230769"), line_total=Decimal("1"))
    lines = [many, replace(many, line_id=uuid.uuid7())]
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines, amount=Decimal("2"))
    assert _codes(refused.value) == {"lines": ["sale.amount_too_big"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_another_shops_rows_refused(
    side_a: Side,
    side_b: Side,
    device_a: Device,
    staff_a: StaffMember,
    staff_b: StaffMember,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # T1: a person or a product of another shop is a bug in the calling code, never a person's mistake: it fails
    # loudly, before anything is written.
    with pytest.raises(ShopMismatch):
        _post(side_a, device_a, staff_b, _story_lines(*pumba))
    their_bag, their_kilo = _pumba(side_b)
    with pytest.raises(ShopMismatch):
        _post(side_a, device_a, staff_a, _story_lines(their_bag, their_kilo))
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_laptop_of_another_shop_refused(
    side_a: Side, side_b: Side, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # T1: the laptop is the one whose key sent the push, so one of another shop can only be a bug: it fails loudly.
    with shop_context(side_b.shop_id):
        their_laptop = Device.objects.create(
            shop=side_b.shop, home_side=side_b, name="Laptop ya B", code=1, key_hash="b" * 64
        )
    with pytest.raises(ShopMismatch):
        _post(side_a, their_laptop, staff_a, _story_lines(*pumba))
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_wrong_step_and_huge_price_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The step is the laptop's (money.rounding_step), whole shillings above 0; a price past what the column holds is
    # refused beside its box, never left for PostgreSQL to refuse with an error that names none.
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[0] = replace(lines[0], list_price=Decimal("10000000000000"))
    with shop_context(side_a.shop_id), pytest.raises(ValidationError) as refused:
        post_sale(
            sale_id=uuid.uuid7(),
            side=side_a,
            number="D1-0012",
            counter=FromTheCounter(device=device_a, device_seq=12, client_time=AT_10_14, received_at=AT_10_14),
            lines=lines,
            step=Decimal("0.5"),
            cash=CashTaken(payment_id=uuid.uuid7(), account=_drawer(side_a), amount=Decimal("61459")),
            occurred_at=AT_10_14,
            by=staff_a,
        )
    assert _codes(refused.value) == {"step": ["sale.step_invalid"], "lines.0.list_price": ["sale.price_invalid"]}


def test_time_with_no_zone_is_a_bug(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 10:14 where? Read in the server's own zone, the sale could land on the wrong shop day: a bug, a ValueError.
    with pytest.raises(ValueError, match="no time zone"):
        _post(side_a, device_a, staff_a, _story_lines(*pumba), occurred_at=AT_10_14.replace(tzinfo=None))


# --- its stock and its buying prices (step 4) -------------------------------------------------------------------------


def _shelf(side: Side) -> StockLocation:
    # The side's one stock place, made with the side (SHOP-2).
    with shop_context(side.shop_id):
        return StockLocation.objects.get(side=side, is_default=True)


def _cost(unit: SellingUnit, cost: str, day: dt.date) -> None:
    # A buying price written straight to its table: set_cost refuses a day gone by, and the story's sale is in the past.
    with shop_context(unit.shop_id):
        ProductCost.objects.create(
            shop_id=unit.shop_id,
            product_id=unit.product_id,
            cost=Decimal(cost),
            effective_from=day,
            source=CostSource.MANUAL,
        )


def _batch(unit: SellingUnit, lot: str, cost: Decimal | None) -> Batch:
    with shop_context(unit.shop_id):
        return find_or_add_batch(
            unit.product,
            lot_number=lot,
            expiry_date=dt.date(2027, 6, 30),
            received_at=AT_10_14,
            by=None,
            unit_cost=cost,
        )


def test_sale_takes_its_stock(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # S1, S2: each line takes its base quantity off the side's shelf, in the stock book, the sale named as its source
    # and dated when it happened: −50 kg for the bag, −0.35 kg loose. The shelf had nothing, so its total goes below 0,
    # kept all the same (D10): the money changed hands, and STK-9 flags it at the day's close.
    sale = _post(side_a, device_a, staff_a, _story_lines(*pumba))
    with shop_context(side_a.shop_id):
        book = StockMovement.objects.filter(source_id=sale.pk).order_by("id")
        assert [row.quantity for row in book] == [Decimal("-50"), Decimal("-0.35")]
        for row in book:
            assert (row.type, row.source_type, row.location_id) == (MovementType.SALE, "sale", _shelf(side_a).pk)
            assert (row.product_id, row.batch_id, row.occurred_at, row.created_by_id) == (
                pumba[0].product_id,
                None,
                AT_10_14,
                staff_a.pk,
            )
        assert StockBalance.objects.get(product_id=pumba[0].product_id).quantity == Decimal("-50.35")


def test_cost_from_the_latest_buying_price(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # ADR-0011: the buying price in force on the sale's day, copied onto each line and its stock line (T4): 1,100 a kg
    # from 15 Dec, not 1,000 from before nor 1,200 from after. The laptop never sends one (02 §17).
    bag, kilo = pumba
    _cost(bag, "1000", dt.date(2026, 12, 1))
    _cost(bag, "1100", dt.date(2026, 12, 15))
    _cost(bag, "1200", dt.date(2026, 12, 20))
    sale = _post(side_a, device_a, staff_a, _story_lines(bag, kilo))
    with shop_context(side_a.shop_id):
        assert [line.unit_cost for line in SaleLine.objects.filter(sale=sale)] == [Decimal("1100")] * 2
        assert [row.unit_cost for row in StockMovement.objects.filter(source_id=sale.pk)] == [Decimal("1100")] * 2


def test_cost_unknown_left_empty(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # No buying price yet: unknown, never a guess (ADR-0011). The profit report says "unknown on N lines" (02 §15).
    sale = _post(side_a, device_a, staff_a, _story_lines(*pumba))
    with shop_context(side_a.shop_id):
        assert [line.unit_cost for line in SaleLine.objects.filter(sale=sale)] == [None, None]
        assert [row.unit_cost for row in StockMovement.objects.filter(source_id=sale.pk)] == [None, None]


def test_cost_from_the_batch(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # D11: a lot that knows its own cost gives it, whatever the product's latest buying price says; a lot with none
    # falls back on that price. Here "pumba" stands for any product with lots (a drug, in the shop).
    bag, kilo = _pumba(side_a, tracks_batches=True)
    _cost(bag, "1100", dt.date(2026, 12, 15))
    costed, uncosted = _batch(bag, "LT-1", Decimal("950")), _batch(bag, "LT-2", None)
    lines = _story_lines(bag, kilo)
    lines = [replace(lines[0], batch=costed), replace(lines[1], batch=uncosted)]
    sale = _post(side_a, device_a, staff_a, lines)
    with shop_context(side_a.shop_id):
        sold = SaleLine.objects.filter(sale=sale).order_by("id")
        assert [(line.batch_id, line.unit_cost) for line in sold] == [
            (costed.pk, Decimal("950")),
            (uncosted.pk, Decimal("1100")),
        ]
        book = StockMovement.objects.filter(source_id=sale.pk).order_by("id")
        assert [(row.batch_id, row.unit_cost) for row in book] == [
            (costed.pk, Decimal("950")),
            (uncosted.pk, Decimal("1100")),
        ]


def test_refused_stock_line_leaves_nothing(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # 03 §5.5, all or nothing: a product with lots sold with no lot is refused by the stock book (S3,
    # stock.batch_required), after the sale, its lines, its cash and its allocation were written in the same
    # transaction. None of them stays: no sale without its stock, no cash in the drawer for a sale that isn't kept.
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, _story_lines(*_pumba(side_a, tracks_batches=True)))
    assert refused.value.code == "stock.batch_required"
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)
    with shop_context(side_a.shop_id):
        assert not StockMovement.objects.exists()


# --- numbers as their columns hold them (the review) ------------------------------------------------------------------


def test_step_with_extra_zeros_kept(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A laptop may send its step as "1.000": whole, so kept as 1.00, never refused with Django's own code for a third
    # place, which no screen has words for (as MONEY-1's review found for a payment's amount).
    with shop_context(side_a.shop_id):
        sale = post_sale(
            sale_id=uuid.uuid7(),
            side=side_a,
            number="D1-0012",
            counter=FromTheCounter(device=device_a, device_seq=12, client_time=AT_10_14, received_at=AT_10_14),
            lines=_story_lines(*pumba),
            step=Decimal("1.000"),
            cash=CashTaken(payment_id=uuid.uuid7(), account=_drawer(side_a), amount=Decimal("61459")),
            occurred_at=AT_10_14,
            by=staff_a,
        )
    assert str(sale.rounding_step) == "1.00"


def test_signalling_nan_cash_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Decimal("sNaN") raises when compared, a server error, not a refusal: so it is refused by name, as any cash that
    # isn't the total is.
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, _story_lines(*pumba), amount=Decimal("sNaN"))
    assert _codes(refused.value) == {"cash": ["sale.paid_not_total"]}


def test_thread_precision_never_cuts_a_quantity(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Python keeps its decimal settings per thread, and other code may lower them: at 5 digits, 1,234.567 kg × 1 would
    # be 1,234.6 kg, and the stock book would be 0.033 kg short. The base quantity is worked out with 40 digits, as
    # SALE-1's sums are, whatever the thread has set.
    _, kilo = pumba
    line = NewLine(
        line_id=uuid.uuid7(),
        product=kilo.product,
        selling_unit=kilo,
        quantity=Decimal("1234.567"),
        list_price=Decimal("1400"),
        floor_price=None,
        unit_price=Decimal("1310"),
        line_total=Decimal("1617283"),
    )
    with localcontext(Context(prec=5)):
        sale = _post(side_a, device_a, staff_a, [line], amount=Decimal("1617283"))
    with shop_context(side_a.shop_id):
        assert SaleLine.objects.get(sale=sale).base_qty == Decimal("1234.567")
        assert StockMovement.objects.get(source_id=sale.pk).quantity == Decimal("-1234.567")


# --- refused up front (the review) ------------------------------------------------------------------------------------


def test_nothing_to_pay_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Goods given away are a loss with a reason (STK-6), not a sale: a total of 0 is refused before anything is written,
    # with a sale's code, never the payment's 0 refused after the sale was inserted.
    lines = [replace(line, unit_price=Decimal("0"), line_total=Decimal("0")) for line in _story_lines(*pumba)]
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines, amount=Decimal("0"))
    assert _codes(refused.value) == {"lines": ["sale.total_zero"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


def test_part_of_a_whole_unit_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 02 §9: only a weighed unit takes decimals. 0.35 of a bag is no bag the laptop's keypad can make: a bug, refused.
    bag, kilo = pumba
    lines = _story_lines(bag, kilo)
    lines[0] = replace(lines[0], quantity=Decimal("0.35"))
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines)
    assert _codes(refused.value) == {"lines.0.quantity": ["sale.quantity_invalid"]}


def test_base_quantity_with_four_places_refused(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # 0.333 of a half-kilo pack is 0.1665 kg, which the stock book can't hold: refused, never rounded (no rounding
    # rule for quantities is agreed, ADR-0024), though 0.333 alone fits.
    with shop_context(side_a.shop_id):
        product = add_product_with_units(
            side_a.shop,
            product_id=uuid.uuid7(),
            name="Mbegu za majani",
            base_unit="kg",
            sides=[StartingSide(side_a)],
            units=[
                NewUnit(
                    unit_id=uuid.uuid7(),
                    price_id=uuid.uuid7(),
                    name="Pakiti nusu kilo",
                    word_one="pakiti",
                    word_many="pakiti",
                    factor=Decimal("0.5"),
                    retail=Decimal("3000"),
                    is_weighed=True,
                )
            ],
            by=None,
        )
        pack = SellingUnit.objects.get(product=product)
    line = NewLine(
        line_id=uuid.uuid7(),
        product=product,
        selling_unit=pack,
        quantity=Decimal("0.333"),
        list_price=Decimal("3000"),
        floor_price=None,
        unit_price=Decimal("3000"),
        line_total=Decimal("999"),
    )
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, [line], amount=Decimal("999"))
    assert _codes(refused.value) == {"lines.0.quantity": ["sale.quantity_invalid"]}


def test_cash_named_with_the_others(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # Every mistake at once (ADR-0040): cash that isn't a Decimal is named beside a price with cents, not after it.
    lines = _story_lines(*pumba)
    lines[0] = replace(lines[0], unit_price=Decimal("61000.50"))
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, lines, amount=61459.0)  # type: ignore[arg-type]
    assert _codes(refused.value) == {"lines.0.unit_price": ["sale.price_invalid"], "cash": ["sale.paid_not_total"]}


# --- the cash's own refusals, beside the cash (the review) ------------------------------------------------------------


def test_payment_id_of_another_sale_refused_beside_the_cash(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A new sale that names an earlier sale's payment id is a bug in the laptop's code, not the same sale sent again:
    # so its refusal is said beside the cash's id, never beside the sale's own `id`, which means "already kept"
    # (SALE-15 answers that one duplicate, safe; this one invalid).
    payment_id = uuid.uuid7()
    _post(side_a, device_a, staff_a, _story_lines(*pumba), payment_id=payment_id)
    with pytest.raises(ValidationError) as refused:
        _post(side_a, device_a, staff_a, _story_lines(*pumba), payment_id=payment_id)
    assert _codes(refused.value) == {"cash.payment_id": ["unique"]}
    assert _counts(side_a.shop_id) == (1, 2, 1, 1)


def test_drawer_of_another_side_refused_beside_the_cash(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # The drawer is take_cash_payment's to check (MONEY-1): side V's drawer for a sale of side D is refused with its
    # code, said beside the cash's account, and nothing of the sale stays.
    with shop_context(side_a.shop_id):
        vyakula = add_side(shop=side_a.shop, code="V", name="Vyakula", by=None)
    with shop_context(side_a.shop_id), pytest.raises(ValidationError) as refused:
        post_sale(
            sale_id=uuid.uuid7(),
            side=side_a,
            number="D1-0012",
            counter=FromTheCounter(device=device_a, device_seq=12, client_time=AT_10_14, received_at=AT_10_14),
            lines=_story_lines(*pumba),
            step=ONE,
            cash=CashTaken(payment_id=uuid.uuid7(), account=_drawer(vyakula), amount=Decimal("61459")),
            occurred_at=AT_10_14,
            by=staff_a,
        )
    assert _codes(refused.value) == {"cash.account": ["payment.account_not_for_side"]}
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)


# --- the laptop's own line ids (the review) ---------------------------------------------------------------------------


def test_lines_keep_the_laptops_ids(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # 03 §6.2: the laptop makes the ids of the sale, its lines and its payment. A line keeps its own, so a return made
    # on the laptop later (SALE-11, SALE-13) names the line it knows, as no laptop pulls sales back (03 §6.1).
    lines = _story_lines(*pumba)
    sale = _post(side_a, device_a, staff_a, lines)
    with shop_context(side_a.shop_id):
        kept = set(SaleLine.objects.filter(sale=sale).values_list("id", flat=True))
    assert kept == {line.line_id for line in lines}


def test_line_id_taken_keeps_nothing(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A line id an earlier sale holds clashes in the database and never overwrites it (03 §5.4): the new sale is kept
    # not at all, its cash and its stock with it, and the earlier line stays as it was.
    first = _story_lines(*pumba)
    _post(side_a, device_a, staff_a, first)
    again = [replace(line, line_id=first[0].line_id) if index == 0 else line for index, line in enumerate(first)]
    again = [replace(line, line_id=uuid.uuid7()) if index == 1 else line for index, line in enumerate(again)]
    with pytest.raises(IntegrityError):
        _post(side_a, device_a, staff_a, again)
    assert _counts(side_a.shop_id) == (1, 2, 1, 1)


def test_receipt_number_blank_or_too_long_refused(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A receipt's number is how the paper in the customer's hand is found again: one of spaces, or past its 20 letters,
    # is refused with a sale's own code, never Django's `blank` or `max_length`, which no screen has words for.
    for number, code in (("   ", "sale.number_missing"), ("V1-" + "0" * 18, "sale.number_too_long")):
        with shop_context(side_a.shop_id), pytest.raises(ValidationError) as refused:
            post_sale(
                sale_id=uuid.uuid7(),
                side=side_a,
                number=number,
                counter=FromTheCounter(device=device_a, device_seq=12, client_time=AT_10_14, received_at=AT_10_14),
                lines=_story_lines(*pumba),
                step=ONE,
                cash=CashTaken(payment_id=uuid.uuid7(), account=_drawer(side_a), amount=Decimal("61459")),
                occurred_at=AT_10_14,
                by=staff_a,
            )
        assert _codes(refused.value) == {"number": [code]}


# --- the review's test gaps -------------------------------------------------------------------------------------------


def test_cost_of_the_shops_day_not_utcs(
    side_a: Side, device_a: Device, staff_a: StaffMember, pumba: tuple[SellingUnit, SellingUnit]
) -> None:
    # A sale at 00:30 on 20 Dec in Arusha is still 19 Dec in UTC: the buying price from 20 Dec counts, the shop's day,
    # not the one from 15 Dec that the UTC date would read (02 §1, ADR-0011).
    bag, kilo = pumba
    _cost(bag, "1100", dt.date(2026, 12, 15))
    _cost(bag, "1200", dt.date(2026, 12, 20))
    just_after_midnight = dt.datetime(2026, 12, 19, 21, 30, tzinfo=dt.UTC)
    sale = _post(side_a, device_a, staff_a, _story_lines(bag, kilo), occurred_at=just_after_midnight)
    with shop_context(side_a.shop_id):
        assert [line.unit_cost for line in SaleLine.objects.filter(sale=sale)] == [Decimal("1200")] * 2


def test_another_shops_side_unit_or_lot_refused_alone(
    side_a: Side,
    side_b: Side,
    device_a: Device,
    staff_a: StaffMember,
    pumba: tuple[SellingUnit, SellingUnit],
) -> None:
    # T1, each on its own: a side of shop B while shop A is open; shop B's unit on shop A's product; shop B's lot on
    # shop A's line. Each fails loudly before anything is written.
    with shop_context(side_a.shop_id), pytest.raises(ShopMismatch):
        post_sale(
            sale_id=uuid.uuid7(),
            side=side_b,
            number="D1-0012",
            counter=FromTheCounter(device=device_a, device_seq=12, client_time=AT_10_14, received_at=AT_10_14),
            lines=_story_lines(*pumba),
            step=ONE,
            cash=CashTaken(payment_id=uuid.uuid7(), account=_drawer(side_a), amount=Decimal("61459")),
            occurred_at=AT_10_14,
            by=staff_a,
        )
    their_bag, _ = _pumba(side_b, tracks_batches=True)
    lines = _story_lines(*pumba)
    with pytest.raises(ShopMismatch):
        _post(side_a, device_a, staff_a, [replace(lines[0], selling_unit=their_bag), lines[1]])
    with pytest.raises(ShopMismatch):
        _post(side_a, device_a, staff_a, [replace(lines[0], batch=_batch(their_bag, "LT-B", None)), lines[1]])
    assert _counts(side_a.shop_id) == (0, 0, 0, 0)
