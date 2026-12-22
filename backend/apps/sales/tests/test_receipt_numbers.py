"""apps/sales/tests/test_receipt_numbers.py — a laptop's last receipt number, as the server knows it (SALE-4, ADR-0007).

The laptop makes its receipts' numbers itself, offline: D1-0012 is side D, laptop 1, its 12th sale. A browser that frees
its storage wipes the laptop's own count; the shop's sales on the server still say where it stood, so the laptop filled
again goes on from it and never hands a customer D1-0001 a second time. Read from the number on the receipt, not from
the laptop that sent it: a rescue file may carry a dying laptop's sale to another one (SYNC-12), and it still used up a
number of the laptop that made it. Fake data only: the repo is public (03 §10).
"""

import pytest

from apps.catalog.models import SellingUnit
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people.models import Device, StaffMember
from apps.sales.selectors import last_receipt_number
from apps.sales.tests.helpers import pumba_units, sold_bag
from apps.shops.models import Shop, Side

pytestmark = pytest.mark.django_db


@pytest.fixture
def bag(side_a: Side) -> SellingUnit:
    return pumba_units(side_a)[0]


def _last(device: Device) -> int:
    with shop_context(device.shop_id):
        return last_receipt_number(device)


def _laptop(shop: Shop, side: Side, code: int, key: str) -> Device:
    # Another laptop of the shop, only its row: `code` is the number its receipts carry.
    with shop_context(shop):
        return Device.objects.create(shop=shop, home_side=side, name=f"Laptop {code}", code=code, key_hash=key * 64)


def test_a_laptop_that_never_sold_is_at_zero(device_a: Device) -> None:
    # Its first sale is then 0001.
    assert _last(device_a) == 0


def test_the_highest_of_its_receipts(side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit) -> None:
    # The highest, not the last to arrive: a rescued sale may come days after the ones that followed it. As numbers,
    # never as words: past 9999 the receipt grows a digit, and as a word "10000" comes before "9999".
    code = device_a.code
    for seq, count in enumerate(("0011", "10000", "9999", "0012"), start=1):
        sold_bag(side_a, device_a, staff_a, number=f"{side_a.code}{code}-{count}", seq=seq, bag=bag)
    assert _last(device_a) == 10_000


def test_another_laptops_receipts_are_not_its_own(
    shop_a: Shop, side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # Laptop 12's number starts with laptop 1's digit: D12-0040 is none of D1's.
    twelfth = _laptop(shop_a, side_a, int(f"{device_a.code}2"), "e")
    sold_bag(side_a, device_a, staff_a, number=f"{side_a.code}{device_a.code}-0003", seq=1, bag=bag)
    sold_bag(side_a, twelfth, staff_a, number=f"{side_a.code}{twelfth.code}-0040", seq=1, bag=bag)
    assert _last(device_a) == 3
    assert _last(twelfth) == 40


def test_a_rescued_sale_counts_for_the_laptop_that_made_it(
    shop_a: Shop, side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # The Dawa laptop died with its 7th sale unsent; the file was loaded on another laptop, which sent it. The customer
    # holds the Dawa laptop's number, so that laptop, wiped and filled again, goes on from 7; the loader sold nothing.
    loader = _laptop(shop_a, side_a, 77, "f")
    sold_bag(side_a, loader, staff_a, number=f"{side_a.code}{device_a.code}-0007", seq=1, bag=bag)
    assert _last(device_a) == 7
    assert _last(loader) == 0


def test_a_side_changed_keeps_the_count(side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit) -> None:
    # The count is the laptop's own, whatever side's letter stands before it: moved from Vyakula to Dawa it goes on.
    sold_bag(side_a, device_a, staff_a, number=f"V{device_a.code}-0020", seq=1, bag=bag)
    sold_bag(side_a, device_a, staff_a, number=f"D{device_a.code}-0021", seq=2, bag=bag)
    assert _last(device_a) == 21


def test_a_number_not_shaped_as_a_receipts_is_passed_over(
    side_a: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # The server keeps a sale whatever its number says (SALE-2), so an odd one must not stop a laptop being filled: no
    # digits after the dash, a word, or more digits than any laptop's count, which every later receipt would carry on
    # from.
    code = device_a.code
    odd = (f"D{code}-", f"D{code}-12a", "RISITI", f"D{code}-9999999999999")
    for seq, number in enumerate(odd, start=1):
        sold_bag(side_a, device_a, staff_a, number=number, seq=seq, bag=bag)
    assert _last(device_a) == 0
    sold_bag(side_a, device_a, staff_a, number=f"D{code}-0004", seq=9, bag=bag)
    assert _last(device_a) == 4


def test_another_shops_sales_are_not_read(
    shop_b: Shop, side_a: Side, side_b: Side, device_a: Device, staff_a: StaffMember, bag: SellingUnit
) -> None:
    # Each shop numbers its own laptops from 1, so both have a D1 (T1). Asked for a laptop of a shop that isn't the one
    # open, it is a bug in the caller, never an answer.
    device_b = _laptop(shop_b, side_b, device_a.code, "b")
    sold_bag(side_a, device_a, staff_a, number=f"D{device_b.code}-0050", seq=1, bag=bag)
    assert _last(device_b) == 0
    with shop_context(side_a.shop_id), pytest.raises(ShopMismatch):
        last_receipt_number(device_b)
