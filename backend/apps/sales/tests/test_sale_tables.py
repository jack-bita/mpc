"""apps/sales/tests/test_sale_tables.py — the rules the sale's three tables keep in PostgreSQL itself (02 §9, SALE-2).

The shop's story (E2, paid in full): on shop A's side (side_a), a bag of pumba agreed at 61,000 and 0.35 kg loose at
1,310, so 459. The total is 61,459, paid in cash into the side's drawer. Rows here are written straight to the tables,
past post_sale, to prove that the database keeps the rules whatever code writes (03 §5.6): a line and an allocation are
never changed or deleted (T2, T4), a sale is never deleted (rule 7), and the numbers agree, list − discount = total and
paid + credit = total. Each test works inside `shop_context(shop_a)`, as a visit does (CORE-2).
"""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from apps.catalog.models import SellingUnit
from apps.catalog.services import NewUnit, StartingSide, add_product_with_units
from apps.core.tenancy import shop_context
from apps.money.models import Payment, PaymentMethod
from apps.people.models import Device, StaffMember
from apps.sales.models import PaymentAllocation, Sale, SaleLine, SaleStatus
from apps.shops.models import PaymentAccountKind, PaymentAccountSide, Side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): a made-up sale at a made-up time.
AT_10_14 = dt.datetime(2026, 12, 19, 7, 14, tzinfo=dt.UTC)  # 10:14 in Arusha (UTC+3)


@pytest.fixture
def bag(side_a: Side) -> SellingUnit:
    # Pumba's "Mfuko 50 kg", 65,000 retail with a floor of 60,000 (E2).
    with shop_context(side_a.shop_id):
        product = add_product_with_units(
            side_a.shop,
            product_id=uuid.uuid7(),
            name="Pumba ya mahindi",
            base_unit="kg",
            sides=[StartingSide(side_a)],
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
                )
            ],
            by=None,
        )
        return SellingUnit.objects.get(product=product)


def _sale(side: Side, device: Device, by: StaffMember, **values: object) -> Sale:
    # A sale written straight to the table, past post_sale: what a bug in our own code could write. The story's
    # numbers by default: 65,000 + 1,400 × 0.35 listed (65,490), 4,031 off, 61,459 paid in full.
    fields: dict[str, object] = {
        "shop_id": side.shop_id,
        "side": side,
        "device": device,
        "device_seq": 1,
        "client_time": AT_10_14,
        "received_at": AT_10_14,
        "created_by": by,
        "number": "D1-0001",
        "status": SaleStatus.COMPLETED,
        "rounding_step": Decimal("1"),
        "list_total": Decimal("65490"),
        "discount_total": Decimal("4031"),
        "total": Decimal("61459"),
        "paid": Decimal("61459"),
        "credit": Decimal("0"),
        "occurred_at": AT_10_14,
        "business_date": dt.date(2026, 12, 19),
        "confirmed_by": by,
        "confirmed_at": AT_10_14,
        "handed_over_by": by,
        "handed_over_at": AT_10_14,
    }
    fields.update(values)
    with shop_context(side.shop_id):
        return Sale.objects.create(**fields)


def _line(sale: Sale, unit: SellingUnit, **values: object) -> SaleLine:
    # The story's bag: 1 at 61,000, listed at 65,000, 4,000 off.
    fields: dict[str, object] = {
        "shop_id": sale.shop_id,
        "sale": sale,
        "product_id": unit.product_id,
        "selling_unit": unit,
        "quantity": Decimal("1"),
        "factor": Decimal("50"),
        "base_qty": Decimal("50"),
        "list_price": Decimal("65000"),
        "floor_price": Decimal("60000"),
        "unit_price": Decimal("61000"),
        "line_total": Decimal("61000"),
        "list_amount": Decimal("65000"),
        "discount": Decimal("4000"),
        "created_by": sale.created_by,
    }
    fields.update(values)
    with shop_context(sale.shop_id):
        return SaleLine.objects.create(**fields)


def _payment(side: Side, by: StaffMember, amount: Decimal = Decimal("61459")) -> Payment:
    # The cash, written straight to its table, as MONEY-1's tests do.
    with shop_context(side.shop_id):
        drawer = PaymentAccountSide.objects.get(side=side, account__kind=PaymentAccountKind.CASH_DRAWER).account
        return Payment.objects.create(
            shop_id=side.shop_id,
            side=side,
            account=drawer,
            method=PaymentMethod.CASH,
            amount=amount,
            received_by=by,
            received_at=AT_10_14,
            created_by=by,
        )


def _allocation(sale: Sale, payment: Payment, amount: Decimal = Decimal("61459")) -> PaymentAllocation:
    with shop_context(sale.shop_id):
        return PaymentAllocation.objects.create(
            shop_id=sale.shop_id, payment=payment, sale=sale, amount=amount, created_by=sale.created_by
        )


# --- a line and an allocation are written once ----------------------------------------------------------------------


def test_sale_line_update_fails_in_database(
    side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # T4: a line's copied price never changes once kept, whatever sends the change: PostgreSQL itself refuses the bag
    # turned into 6,100 by an UPDATE that skips save(), and a DELETE.
    line = _line(_sale(side_a, device_a, staff_a), bag)
    with shop_context(side_a.shop_id):
        with pytest.raises(IntegrityError), transaction.atomic():
            SaleLine.objects.filter(pk=line.pk).update(unit_price=Decimal("6100"))
        with pytest.raises(IntegrityError), transaction.atomic():
            SaleLine.objects.filter(pk=line.pk).delete()


def test_allocation_delete_fails_in_database(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # Rule 2: an allocation is a ledger row: the money that paid a sale is never moved to another, nor taken away.
    allocation = _allocation(_sale(side_a, device_a, staff_a), _payment(side_a, staff_a))
    with shop_context(side_a.shop_id):
        with pytest.raises(IntegrityError), transaction.atomic():
            PaymentAllocation.objects.filter(pk=allocation.pk).update(amount=Decimal("1"))
        with pytest.raises(IntegrityError), transaction.atomic():
            PaymentAllocation.objects.filter(pk=allocation.pk).delete()


def test_sale_delete_fails_in_database(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # Rule 7: nothing is deleted. A wrong sale is cancelled (SALE-11), never made to vanish from the day's book.
    sale = _sale(side_a, device_a, staff_a)
    with shop_context(side_a.shop_id), pytest.raises(IntegrityError), transaction.atomic():
        Sale.objects.filter(pk=sale.pk).delete()


def test_allocation_whole_above_zero(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # Whole shillings above 0 (Jack, 16 Nov 2026): an allocation of nothing, below nothing, or with cents is a bug.
    sale = _sale(side_a, device_a, staff_a)
    payment = _payment(side_a, staff_a)
    for amount in (Decimal("0"), Decimal("-500"), Decimal("100.50")):
        with pytest.raises(IntegrityError, match="allocation_whole_above_zero"), transaction.atomic():
            _allocation(sale, payment, amount)


# --- the numbers agree ----------------------------------------------------------------------------------------------


def test_sale_totals_agree_in_database(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # 02 §15: list − discount = total, and paid + credit = total, on every sale, whatever code wrote it (SALE-1).
    with pytest.raises(IntegrityError, match="list_minus_discount_is_total"), transaction.atomic():
        _sale(side_a, device_a, staff_a, discount_total=Decimal("4000"))
    with pytest.raises(IntegrityError, match="paid_and_credit_make_the_total"), transaction.atomic():
        _sale(side_a, device_a, staff_a, paid=Decimal("60000"))


def test_line_totals_agree_in_database(side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit) -> None:
    # A line too: its list amount − its discount = its total (02 §9), and its base quantity is its quantity × its size
    # (S2): 1 bag is 50 kg, never 5.
    sale = _sale(side_a, device_a, staff_a)
    with pytest.raises(IntegrityError, match="line_list_minus_discount_is_total"), transaction.atomic():
        _line(sale, bag, discount=Decimal("3000"))
    with pytest.raises(IntegrityError, match="line_base_qty_is_quantity_times_factor"), transaction.atomic():
        _line(sale, bag, base_qty=Decimal("5"))


def test_line_discount_may_be_below_zero(
    side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # A bag sold above its list price, at 66,000, has a discount of −1,000 (SALE-1's above_list): kept, as no rule asks
    # discount >= 0. The screen decides what to do with such a price (SALE-3).
    sale = _sale(side_a, device_a, staff_a)
    line = _line(sale, bag, unit_price=Decimal("66000"), line_total=Decimal("66000"), discount=Decimal("-1000"))
    assert line.discount == Decimal("-1000")


def test_two_sales_may_share_a_number(side_a: Side, device_a: Device, staff_a: StaffMember) -> None:
    # Jack (SALE-2: A): a laptop wiped and counting again from 1 prints D1-0001 a second time. Both sales are kept: the
    # money changed hands, and a refusal would be sent again at every push.
    first = _sale(side_a, device_a, staff_a)
    second = _sale(side_a, device_a, staff_a, device_seq=2)
    with shop_context(side_a.shop_id):
        assert Sale.objects.filter(number="D1-0001").count() == 2
    assert first.pk != second.pk


def test_lines_and_allocations_name_who_wrote_them(
    side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # X3: every write names the person, as a payment does (money_payment_typed_by_someone): a sale's line and its money
    # link are written at the counter by its seller, never by the system, so the table refuses one that names nobody.
    sale = _sale(side_a, device_a, staff_a)
    with pytest.raises(IntegrityError, match="saleline_written_by_someone"), transaction.atomic():
        _line(sale, bag, created_by=None)
    payment = _payment(side_a, staff_a)
    with (
        shop_context(side_a.shop_id),
        pytest.raises(IntegrityError, match="paymentallocation_written_by_someone"),
        transaction.atomic(),
    ):
        PaymentAllocation.objects.create(shop_id=sale.shop_id, payment=payment, sale=sale, amount=Decimal("61459"))
