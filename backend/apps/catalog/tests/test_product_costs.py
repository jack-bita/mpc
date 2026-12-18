"""apps/catalog/tests/test_product_costs.py — a product's dated buying prices, and who may see and type them (CAT-2).

A buying price is what the shop paid, per base unit of the product: Pumba at 1,100 a kg (02 §6). Profit is worked out
from the latest one (ADR-0011); no row is "unknown", never a guess. Like a price, it is a dated row, never changed, the
row written last counting on its day. Unlike a price, it never leaves the server: no line in the change log, so no
laptop holds one (02 §17), as a loader at the counter must never see what the shop paid (spec §6).

    who                                               sees it?   types it?
    the manager (cost.view and price.change, all)     yes        yes
    the Order writer on Vyakula (price.change)        no         no      a writer sets prices, not buying prices
    someone with cost.view alone                      yes        no      seeing is not changing

Both keys are asked on every side the product is sold on (Jack, CAT-1: B). The shop: shop A with Dawa (side_a) and
Vyakula (foods_a); staff_a is the Order writer on Vyakula, staff_a2 a Manager on every side. Each test works inside
`shop_context(shop_a)`, as a visit does (CORE-2).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from pytest_django import Settings

from apps.catalog.models import CostSource, Product, ProductCost
from apps.catalog.selectors import buying_price
from apps.catalog.services import StartingSide, add_product, archive_product, set_cost
from apps.catalog.tests.sql_by_hand import insert_copy
from apps.core.links import UnknownLinkType, link_type_of
from apps.core.models import Change
from apps.core.permissions import Permission, RoleTemplate
from apps.core.tenancy import ShopMismatch, shop_context
from apps.people.models import StaffMember
from apps.people.services import grant_permission, suspend
from apps.shops.models import Shop, Side
from apps.shops.selectors import shop_today
from apps.shops.services import add_side

pytestmark = pytest.mark.django_db

# Fake data only (rule 10): made-up products and buying prices.
PUMBA = "Pumba ya mahindi"
LICK = "Chumvi ya ng'ombe"
COST = Decimal("1100")

GiveRole = Callable[[StaffMember, RoleTemplate, Side | None], None]


@pytest.fixture
def foods_a(shop_a: Shop) -> Side:
    # Shop A's second side, beside side_a (Dawa), made the way the app makes one (SHOP-2).
    with shop_context(shop_a):
        return add_side(shop=shop_a, code="F", name="Vyakula", by=None)


@pytest.fixture
def writer(staff_a: StaffMember, foods_a: Side, give_role: GiveRole) -> StaffMember:
    # An Order writer on Vyakula alone: price.change there, and no cost.view (PPL-3's template).
    give_role(staff_a, RoleTemplate.ORDER_WRITER, foods_a)
    return staff_a


@pytest.fixture
def manager(staff_a2: StaffMember, give_role: GiveRole) -> StaffMember:
    give_role(staff_a2, RoleTemplate.MANAGER, None)
    return staff_a2


def _product(shop: Shop, *sides: Side, name: str = PUMBA) -> Product:
    # A product of `shop` in kg on the sides given, added by the system.
    with shop_context(shop):
        return add_product(
            shop, product_id=uuid.uuid7(), name=name, base_unit="kg", sides=[StartingSide(s) for s in sides], by=None
        )


def _set(
    product: Product,
    by: StaffMember | None,
    cost: Decimal = COST,
    day: dt.date | None = None,
    cost_id: uuid.UUID | None = None,
) -> ProductCost:
    # set_cost for `product`, from the shop's today unless a day is given; a new id, made now, unless one is given, as a
    # form makes its id when it opens (ADR-0007).
    with shop_context(product.shop_id):
        return set_cost(
            product,
            cost_id=cost_id or uuid.uuid7(),
            cost=cost,
            effective_from=day or shop_today(product.shop),
            by=by,
        )


def _seen(product: Product, by: StaffMember | None, day: dt.date | None = None) -> ProductCost | None:
    with shop_context(product.shop_id):
        return buying_price(product, on=day or shop_today(product.shop), by=by)


def _row(product: Product, **fields: object) -> ProductCost:
    # An unsaved buying price of `product`, typed by hand from today: the table's own rules are tried with it.
    values: dict[str, object] = {
        "shop_id": product.shop_id,
        "product": product,
        "cost": COST,
        "effective_from": shop_today(product.shop),
        "source": CostSource.MANUAL,
        **fields,
    }
    return ProductCost(**values)


def _code(refused: pytest.ExceptionInfo[ValidationError]) -> set[str]:
    # Every code a refusal holds, filed under a field or not.
    error = refused.value
    if hasattr(error, "error_dict"):
        return {e.code for errors in error.error_dict.values() for e in errors if e.code}
    return {e.code for e in error.error_list if e.code}


def test_cost_seen_only_with_cost_view(
    shop_a: Shop, side_a: Side, foods_a: Side, writer: StaffMember, manager: StaffMember
) -> None:
    # The manager sees what the shop paid; the Order writer, who sets prices on Vyakula, doesn't (spec §6). Given
    # cost.view on Vyakula, the writer sees Pumba's, sold there alone, but not the lick's, sold on Dawa too.
    pumba = _product(shop_a, foods_a)
    lick = _product(shop_a, side_a, foods_a, name=LICK)
    _set(pumba, manager)
    _set(lick, manager)
    seen = _seen(pumba, manager)
    assert seen is not None and seen.cost == COST
    with pytest.raises(PermissionDenied):
        _seen(pumba, writer)

    with shop_context(shop_a):
        grant_permission(writer, Permission.COST_VIEW, side=foods_a, by=None)
    assert _seen(pumba, writer) is not None
    with pytest.raises(PermissionDenied):
        _seen(lick, writer)


def test_cost_typed_only_with_both_keys(
    shop_a: Shop, foods_a: Side, writer: StaffMember, staff_a2: StaffMember
) -> None:
    # Typing a buying price asks both keys, as seeing pay does (WAGE-1): price.change alone (the writer) is refused, as
    # they would type what they can't see; cost.view alone (staff_a2, given it) is refused, as seeing is not changing.
    pumba = _product(shop_a, foods_a)
    with shop_context(shop_a):
        grant_permission(staff_a2, Permission.COST_VIEW, side=None, by=None)
    with pytest.raises(PermissionDenied):
        _set(pumba, writer)
    with pytest.raises(PermissionDenied):
        _set(pumba, staff_a2)

    with shop_context(shop_a):
        grant_permission(writer, Permission.COST_VIEW, side=foods_a, by=None)
    assert _set(pumba, writer).created_by_id == writer.pk


def test_cost_never_in_the_change_log(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # 02 §17: buying prices never go to the laptops. The change log is what the laptops pull, so a buying price writes
    # no line there at all, of any kind.
    pumba = _product(shop_a, side_a)
    with shop_context(shop_a):
        lines = Change.objects.count()
    _set(pumba, manager)
    with shop_context(shop_a):
        assert Change.objects.count() == lines


def test_buying_prices_have_no_type_code() -> None:
    # The change log, the edit history and the audit trail name a row by its table's type code (apps/core/links.py).
    # A buying price has none, on purpose: no line in any of them can ever name one, so none can carry it to a laptop.
    with pytest.raises(UnknownLinkType):
        link_type_of(ProductCost())


def test_a_suspended_manager_sees_and_types_no_buying_price(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # X2: suspended, the manager holds no key anywhere: what the shop paid is closed to them, read or typed, from the
    # moment of the suspension, as keys are read afresh at each action.
    pumba = _product(shop_a, side_a)
    _set(pumba, manager)
    with shop_context(shop_a):
        suspend(manager, by=None, reason="Uchunguzi")
    with pytest.raises(PermissionDenied):
        _seen(pumba, manager)
    with pytest.raises(PermissionDenied):
        _set(pumba, manager)


def test_latest_cost_wins_and_none_is_unknown(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # No row: unknown (ADR-0011), never a guess. Then the latest that has started counts: a buying price from the 11th
    # waits for its day.
    pumba = _product(shop_a, side_a)
    today = shop_today(shop_a)
    assert _seen(pumba, manager) is None
    _set(pumba, manager)
    _set(pumba, manager, Decimal("1200"), day=today + dt.timedelta(days=10))
    on_the_9th = _seen(pumba, manager, today + dt.timedelta(days=9))
    on_the_10th = _seen(pumba, manager, today + dt.timedelta(days=10))
    assert on_the_9th is not None and on_the_10th is not None
    assert (on_the_9th.cost, on_the_10th.cost) == (COST, Decimal("1200"))


def test_same_day_cost_fix_wins(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # 110 typed for 1,100: one more row for today, which counts; the slip stays in the history. Written last, not the
    # newest id: the fix's form opened first, so its id is the older one (as in test_same_day_fix_wins).
    pumba = _product(shop_a, side_a)
    fix_id = uuid.uuid7()
    _set(pumba, manager, Decimal("110"))
    fix = _set(pumba, manager, cost_id=fix_id)
    seen = _seen(pumba, manager)
    assert seen is not None and seen.pk == fix.pk


def test_cost_whole_shillings_above_zero(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # The shop's money has no cents (Jack, 16 Nov 2026); a buying price of 0 or less is a typo. STK-3 rounds a bag's
    # cost over its kilos before it is kept.
    pumba = _product(shop_a, side_a)
    with shop_context(shop_a):
        for amount in (Decimal("0"), Decimal("-1"), Decimal("1166.66")):
            with pytest.raises(ValidationError) as refused:
                _row(pumba, cost=amount).full_clean()
            assert refused.value.message_dict.keys() == {"cost"}
            assert _code(refused) == {"product_cost.amount_invalid"}
            with pytest.raises(IntegrityError, match="catalog_productcost_whole_above_zero"), transaction.atomic():
                _row(pumba, cost=amount).save()
        # NaN, which PostgreSQL counts above every number: Django refuses it before any save, but SQL typed by hand
        # doesn't, and the table refuses it all the same.
        saved = _row(pumba)
        saved.save()
        with pytest.raises(IntegrityError, match="catalog_productcost_whole_above_zero"), transaction.atomic():
            insert_copy(saved, id=uuid.uuid7(), cost=Decimal("NaN"))
    with pytest.raises(ValidationError) as refused:
        _set(pumba, manager, Decimal("1166.66"))
    assert _code(refused) == {"product_cost.amount_invalid"}


def test_cost_source_known(shop_a: Shop, side_a: Side) -> None:
    # Where it came from: a delivery, the opening count, typed by hand, or an import. A fifth word is a bug.
    pumba = _product(shop_a, side_a)
    with shop_context(shop_a), pytest.raises(IntegrityError, match="catalog_productcost_source_known"):
        _row(pumba, source="guess").save()


def test_cost_rows_never_changed_or_deleted(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Rule 2: a dated rule is a ledger. What the shop paid on a day stays what it paid; a fix is a new row.
    pumba = _product(shop_a, side_a)
    cost = _set(pumba, manager)
    with shop_context(shop_a):
        with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
            ProductCost.objects.filter(pk=cost.pk).update(cost=Decimal("900"))
        with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
            ProductCost.objects.filter(pk=cost.pk).delete()
    cost.refresh_from_db()
    assert cost.cost == COST


def test_cost_before_today_refused(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # A buying price for a day gone by would change the profit of sales already made: they copied theirs (SALE-2, T4),
    # and a report would no longer match them. Today is still open, for a fix.
    pumba = _product(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _set(pumba, manager, day=shop_today(shop_a) - dt.timedelta(days=1))
    assert _code(refused) == {"product_cost.date_past"}


def test_archived_product_gets_no_cost(shop_a: Shop, side_a: Side, manager: StaffMember) -> None:
    # Off every list, it is neither bought nor sold: bring it back first. Its old buying prices are still read.
    pumba = _product(shop_a, side_a)
    _set(pumba, manager)
    with shop_context(shop_a):
        fresh = Product.objects.get(pk=pumba.pk)
        archive_product(fresh, version=fresh.version, reason="Haiuzwi tena", by=manager)
    with pytest.raises(ValidationError) as refused:
        _set(pumba, manager)
    assert _code(refused) == {"product.archived"}
    assert _seen(pumba, manager) is not None


def test_system_reads_and_types_with_no_key(shop_a: Shop, side_a: Side) -> None:
    # by=None is the system: a sale's posting copies the buying price onto its line (SALE-2), with nobody's key.
    pumba = _product(shop_a, side_a)
    _set(pumba, None)
    assert _seen(pumba, None) is not None


def test_costs_stay_in_one_shop(shop_a: Shop, side_a: Side, shop_b: Shop, side_b: Side, staff_b: StaffMember) -> None:
    # T1: a person of shop B on shop A's product, or shop B's product while shop A is open, is a bug in the calling
    # code: a server error, before anything is read or written. Never a quiet "unknown" for the system's read, as a
    # sale's posting that asked for the wrong shop's product would then keep a line with no buying price, unseen.
    pumba = _product(shop_a, side_a)
    theirs = _product(shop_b, side_b)
    _set(theirs, None)
    with pytest.raises(ShopMismatch):
        _set(pumba, staff_b)
    with pytest.raises(ShopMismatch):
        _seen(pumba, staff_b)
    with shop_context(shop_a):
        with pytest.raises(ShopMismatch):
            set_cost(theirs, cost_id=uuid.uuid7(), cost=COST, effective_from=shop_today(shop_b), by=None)
        with pytest.raises(ShopMismatch):
            buying_price(theirs, on=shop_today(shop_b), by=None)
        assert not ProductCost.objects.exists()
    with shop_context(shop_b):
        assert ProductCost.objects.count() == 1


def test_on_the_demo_a_seed_products_buying_price_starts_tomorrow(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # CAT-5 (Jack: the seed's prices start from tomorrow), as a selling price: a visitor's buying price on the seed's
    # Pumba waits for tomorrow, which the morning's seed never reaches, so the profit every visitor sees today stays the
    # seed's. Beside the day's box; nothing is saved.
    settings.DEMO_SEED = True
    pumba = _product(shop_a, side_a)
    with pytest.raises(ValidationError) as refused:
        _set(pumba, manager)
    assert refused.value.error_dict.keys() == {"effective_from"}
    assert _code(refused) == {"demo.prices_from_tomorrow"}

    tomorrow = shop_today(shop_a) + dt.timedelta(days=1)
    _set(pumba, manager, day=tomorrow)
    assert _seen(pumba, manager) is None
    coming = _seen(pumba, manager, tomorrow)
    assert coming is not None and coming.cost == COST


def test_a_visitors_own_products_buying_price_starts_today(
    shop_a: Shop, side_a: Side, manager: StaffMember, settings: Settings
) -> None:
    # A product a visitor added names them as its adder: its buying price may start today.
    settings.DEMO_SEED = True
    with shop_context(shop_a):
        own = add_product(
            shop_a, product_id=uuid.uuid7(), name=PUMBA, base_unit="kg", sides=[StartingSide(side_a)], by=manager
        )
    _set(own, manager)
    seen = _seen(own, manager)
    assert seen is not None and seen.cost == COST
