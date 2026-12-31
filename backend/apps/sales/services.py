"""apps/sales/services.py — every write to the sale's tables (02 §9, 03 §5.5): today a cash sale kept whole (SALE-2).

    10:14  Asha sells a bag of pumba at 61,000 and 0.35 kg at 1,310, and takes 61,459 in cash:
           post_sale(...)  → Sale V1-0012 · completed · 61,459
                             ├ SaleLine  1 × Mfuko 50 kg   61,000 (4,000 off)
                             ├ SaleLine  0.35 × Kilo         459 (31 off)
                             ├ Payment   61,459 cash, into the side's drawer (take_cash_payment, MONEY-1)
                             └ PaymentAllocation  that payment → this sale, 61,459

One document, one transaction (03 §5.5): all of it is kept, or none. Each line keeps its total as the laptop agreed it
with the customer, the money that changed hands (Jack, SALE-15: B); its list amount is the server's own, worked out
with the same function the laptop uses (SALE-1), from the prices the laptop copied, so a new price never changes a sale
already made (02 §17), and its discount lies between the two. The goods leave the side's shelf in the stock book
(post_movements, STK-1), each line with the buying price the server copies onto it (ADR-0011), which no laptop ever
holds. The sale document's saving code calls it, for each sale a laptop pushes (apps/sales/documents.py, SALE-15): the
push asks who may (sale.write, sale.take_payment), and the saving code flags what only the server can check (an archived
product, a price below the floor, its own sums differing).
So post_sale asks no key and raises no flag. What it refuses is what can't be kept at all, a bug in the laptop's code,
never a person's mistake: no lines, money that isn't the total, a unit of another product, a number its column can't
hold. Each with its code, beside its box, all together (ADR-0040). A row of another shop is a server error (T1).
"""

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext

from django.core.exceptions import ValidationError

from apps.catalog.models import Product, SellingUnit
from apps.catalog.selectors import buying_price
from apps.core.changes import recording_changes
from apps.core.links import link_type_of
from apps.core.numbers import fit_money, fit_quantity
from apps.core.tenancy import ShopMismatch, current_shop
from apps.inventory.models import Batch, MovementType
from apps.inventory.services import StockLine, post_movements
from apps.money.services import take_cash_payment
from apps.people.models import Device, StaffMember
from apps.sales.calculations import LineSums, line_sums, sale_totals
from apps.sales.models import PaymentAllocation, PriceTier, Sale, SaleLine, SaleStatus
from apps.shops.models import PaymentAccount, Shop, Side, StockLocation
from apps.shops.selectors import shop_day

# Enough digits for a quantity × a size, whatever the caller's thread has set: each has at most 14 digits, so the
# product has at most 28, and Python's default keeps 28 only if nobody lowered it. The same 40 as SALE-1's sums.
_EXACT = Context(prec=40)


@dataclass(frozen=True)
class FromTheCounter:
    """What only the push knows of a sale (SYNC-4): the laptop whose key sent it, its number there, the laptop's clock
    when it was made, and the server's when it arrived. SALE-15 fills it from the pushed document."""

    device: Device
    device_seq: int
    client_time: dt.datetime
    received_at: dt.datetime


@dataclass(frozen=True)
class NewLine:
    """One line as the laptop sold it: its id, the laptop's UUIDv7 (03 §6.2), so a return made on the laptop can name
    it; the product and its selling unit, how many, and the three prices it copied from
    its own price list (02 §9): the list price of the sale's tier, the floor (None: no bargaining) and the price agreed.
    `line_total`: the line's amount as the laptop worked it out and the customer paid it, kept as sent, even where the
    server's own sum differs (03 §5.5, Jack, SALE-15: B); the difference is the caller's to flag.
    `batch`: the lot the laptop picked, for a drug; None for a product without lots (S3)."""

    line_id: uuid.UUID
    product: Product
    selling_unit: SellingUnit
    quantity: Decimal
    list_price: Decimal
    floor_price: Decimal | None
    unit_price: Decimal
    line_total: Decimal
    batch: Batch | None = None


@dataclass(frozen=True)
class CashTaken:
    """The cash the customer handed over: the payment's id, as the laptop made it, the drawer, and how much."""

    payment_id: uuid.UUID
    account: PaymentAccount
    amount: Decimal


def post_sale(
    *,
    sale_id: uuid.UUID,
    side: Side,
    number: str,
    counter: FromTheCounter,
    lines: Sequence[NewLine],
    step: Decimal,
    cash: CashTaken,
    occurred_at: dt.datetime,
    by: StaffMember,
) -> Sale:
    """Keep a one-screen cash sale, paid in full and handed over at once (02 §14): the sale, its lines with their agreed
    totals, the cash into the side's drawer, and the allocation saying that cash paid this sale, in one transaction.
    `sale_id`: the laptop's UUIDv7, so the same sale sent twice clashes and is never kept twice (03 §5.5). `number`: the
    receipt's, as the laptop printed it. `step`: the rounding step the laptop worked the sale out with, copied onto it
    (T4). `occurred_at`: when it happened in the shop. `by`: who sold it, who took the money and handed it over. Read
    inside the side's shop. Refuses, each beside its box: a receipt number blank or past 20 letters
    (sale.number_missing, sale.number_too_long); no lines (sale.no_lines), or nothing to pay (sale.total_zero);
    a quantity that isn't above 0 with at most 3 places, whole unless weighed, or whose base quantity needs more
    (sale.quantity_invalid); a price or a line total that isn't whole shillings, the list and the floor above 0, the
    floor no higher than the list (sale.price_invalid); a unit of another product (sale.unit_not_of_product); a step
    that isn't whole above 0 (sale.step_invalid); a line or a total its money column can't hold, the server's own sums
    included (sale.amount_too_big); cash that isn't the agreed total (sale.paid_not_total); and what
    take_cash_payment refuses, beside the cash's boxes (cash.payment_id, cash.account). Returns the sale as saved."""
    _check_shops(side, counter, lines, by)
    # A moment with no time zone is a bug too: 10:14 where? It would be read as the server's own zone, hours off, and
    # the sale could land on the wrong shop day.
    if occurred_at.tzinfo is None:
        raise ValueError("post_sale was given an occurred_at with no time zone.")
    sums = _checked_sums(number, lines, step, cash)
    # Kept as its column holds it, two places: a step sent as "1.000" is whole, and would otherwise be refused by
    # Django's own check of a third place, with a code no screen has words for (MONEY-1's review). Never a rounding.
    step = fit_money(step)
    totals = sale_totals(sums, cash.amount)
    shop = Shop.objects.get(pk=side.shop_id)  # the shop's row, for its time zone; not a guarded table
    # 02 §1: the shop's own day, as its drawer and its report count it, not the server's UTC one. Its buying prices too.
    # Asked where take_cash_payment asks its drawer's day (CASH-1), so the sale and its cash are always of one day.
    business_date = shop_day(shop, occurred_at)
    with recording_changes(side.shop_id):
        sale = Sale(
            id=sale_id,
            shop_id=side.shop_id,
            side=side,
            device=counter.device,
            device_seq=counter.device_seq,
            client_time=counter.client_time,
            received_at=counter.received_at,
            created_by=by,
            number=number,
            status=SaleStatus.COMPLETED,
            price_tier=PriceTier.RETAIL,  # jumla is SALE-10's
            rounding_step=step,
            list_total=totals.list_total,
            discount_total=totals.discount_total,
            total=totals.total,
            paid=totals.paid,
            credit=totals.credit,
            occurred_at=occurred_at,
            business_date=business_date,
            # One screen, one person, one moment: the seller took the money and handed the goods over.
            confirmed_by=by,
            confirmed_at=occurred_at,
            handed_over_by=by,
            handed_over_at=occurred_at,
        )
        # The row's own checks, before anything is written: an id this shop already holds is refused beside `id`, the
        # answer of the same sale sent again (03 §5.5).
        sale.full_clean()
        # An INSERT, never an UPDATE: an id another row holds, of this shop or another, clashes loudly and never
        # overwrites it (03 §5.4). The sale comes first, so a second post of it stops here, before its cash or its
        # stock: post_movements has no guard of its own against a repeat (STK-1), the sale's id is that guard.
        sale.save(force_insert=True)
        # Where the stock leaves from: the side's one shelf (D2); R1 has no other place to sell from.
        shelf = StockLocation.objects.get(side=side, is_default=True)
        stock: list[StockLine] = []
        for line, line_sum in zip(lines, sums, strict=True):
            base_qty = _base_qty(line)
            cost = _unit_cost(line, business_date)
            # An INSERT with the laptop's id: one another row holds, of this shop or another, clashes in the database
            # and never overwrites it (03 §5.4); the whole sale goes with it.
            SaleLine(
                id=line.line_id,
                shop_id=side.shop_id,
                sale=sale,
                product=line.product,
                selling_unit=line.selling_unit,
                quantity=line.quantity,
                factor=line.selling_unit.factor,
                base_qty=base_qty,
                list_price=line.list_price,
                floor_price=line.floor_price,
                unit_price=line.unit_price,
                line_total=line_sum.line_total,
                list_amount=line_sum.list_amount,
                discount=line_sum.discount,
                unit_cost=cost,
                batch=line.batch,
                created_by=by,
            ).save(force_insert=True)
            # Out of the stock, in the base unit (S2): the bag's −50 kg. copy_negate, never a minus sign, which
            # rounds to the thread's own digits. The same buying price as the line, so the stock book and the sale tell
            # one story of what the goods cost (T4).
            stock.append(
                StockLine(
                    location=shelf,
                    product=line.product,
                    quantity=base_qty.copy_negate(),
                    batch=line.batch,
                    unit_cost=cost,
                )
            )
        # The cash, through the one service that keeps a payment: it checks and locks the drawer, the first lock in 03
        # §5.5's order (then the products, then the change numbers). Its own atomic() joins this block.
        try:
            payment = take_cash_payment(
                payment_id=cash.payment_id,
                side=side,
                account=cash.account,
                amount=cash.amount,
                received_by=by,
                received_at=occurred_at,
                by=by,
            )
        except ValidationError as refusal:
            # Its refusals said beside the cash, never beside the sale's own boxes: a payment id another sale holds is a
            # bug in the laptop's code, where the sale's own `id` taken means the same sale sent again (03 §5.5).
            raise _beside_the_cash(refusal) from refusal
        # The whole payment pays this sale: cash only, and the cash is the total (checked above).
        PaymentAllocation(shop_id=side.shop_id, payment=payment, sale=sale, amount=payment.amount, created_by=by).save(
            force_insert=True
        )
        # The goods off the shelf, last: post_movements locks each product in id order, after the drawer, so two sales
        # never wait on each other in a ring (03 §5.5), and names each total it changes for the laptops (STK-2), its
        # numbers coming at this block's end. Never refused below 0 (D10): the money changed hands; STK-9 flags it.
        # A line it refuses (a drug with no lot, S3) undoes the whole sale, its cash included: all or nothing.
        post_movements(
            type=MovementType.SALE,
            lines=stock,
            source_type=link_type_of(sale),
            source_id=sale.pk,
            occurred_at=occurred_at,
            by=by,
        )
    return sale


# take_cash_payment's boxes, and the cash's where post_sale's caller wrote them (CashTaken).
_CASH_BOXES = {"id": "cash.payment_id", "amount": "cash.amount", "account": "cash.account"}


def _beside_the_cash(refusal: ValidationError) -> ValidationError:
    # The payment's refusal, each mistake moved to the cash's own box; one that names no box stays the cash's.
    problems = refusal.error_dict if hasattr(refusal, "error_dict") else {"cash": refusal.error_list}
    return ValidationError({_CASH_BOXES.get(box, "cash"): errors for box, errors in problems.items()})


def _unit_cost(line: NewLine, day: dt.date) -> Decimal | None:
    # What one base unit cost the shop, copied onto the line (T4): a lot's own, for a drug whose delivery said (D11),
    # else the product's buying price in force on the sale's day (ADR-0011); None when neither is known, never a guess.
    # Read here, on the server, as no laptop ever holds a buying price (02 §17); by the system (by=None), as no person
    # sees it here.
    if line.batch is not None and line.batch.unit_cost is not None:
        return line.batch.unit_cost
    latest = buying_price(line.product, on=day, by=None)
    return None if latest is None else latest.cost


def _check_shops(side: Side, counter: FromTheCounter, lines: Sequence[NewLine], by: StaffMember) -> None:
    # T1 first, before anything is read or written: a side of a shop other than the one open, or a laptop, a person, a
    # product, a unit or a lot of another shop than the side's, is a bug in the calling code, never a person's mistake.
    # The drawer is take_cash_payment's to check, as it checks its own.
    if side.shop_id != current_shop():
        raise ShopMismatch("post_sale was given a side of another shop.")
    if counter.device.shop_id != side.shop_id:
        raise ShopMismatch("post_sale was given a laptop of another shop.")
    if by.shop_id != side.shop_id:
        raise ShopMismatch("post_sale was given a person of another shop.")
    for line in lines:
        rows = (line.product, line.selling_unit, line.batch)
        if any(row is not None and row.shop_id != side.shop_id for row in rows):
            raise ShopMismatch("post_sale was given a product, a unit or a lot of another shop.")


def _checked_sums(number: str, lines: Sequence[NewLine], step: Decimal, cash: CashTaken) -> list[LineSums]:
    # Every box of the sale checked, all together, so the laptop's flag names every mistake at once (ADR-0040); then
    # each line's sums, its agreed total beside the server's list amount, and the money against the agreed total.
    errors: dict[str, list[ValidationError]] = {}
    # The receipt's number, how the paper in the customer's hand is found again: with a letter, and within its column,
    # each with a sale's own code, before Django's `blank` and `max_length`, which no screen has words for.
    if not number.strip():
        errors["number"] = [ValidationError("A receipt has a number.", code="sale.number_missing")]
    elif len(number) > Sale._meta.get_field("number").max_length:  # type: ignore[operator]
        errors["number"] = [ValidationError("A receipt number this long can't be kept.", code="sale.number_too_long")]
    if not lines:
        errors["lines"] = [ValidationError("A sale has at least one line.", code="sale.no_lines")]
    if not _whole(step, above_zero=True):
        errors["step"] = [ValidationError("A rounding step is whole shillings above 0.", code="sale.step_invalid")]
    for index, line in enumerate(lines):
        where = f"lines.{index}"
        if not _quantity(line.quantity, line.selling_unit):
            errors[f"{where}.quantity"] = [
                ValidationError("A quantity is above 0, with at most 3 places.", code="sale.quantity_invalid")
            ]
        prices: list[tuple[str, Decimal, bool]] = [("list_price", line.list_price, True)]
        if line.floor_price is not None:
            prices.append(("floor_price", line.floor_price, True))
        prices.append(("unit_price", line.unit_price, False))
        # The agreed total is money the customer paid: whole shillings, never below 0, as a price is.
        prices.append(("line_total", line.line_total, False))
        for box, price, above_zero in prices:
            if not _whole(price, above_zero=above_zero):
                errors[f"{where}.{box}"] = [ValidationError("A price is whole shillings.", code="sale.price_invalid")]
        # P2: floor ≤ list, as the price rows keep them (CAT-2). A floor above its list is a bug in the laptop's copy,
        # refused here: the price check SALE-15 runs after posting raises on it, a server error the push would answer
        # with `retry`, and the laptop would send the same sale for ever.
        if (
            f"{where}.floor_price" not in errors
            and f"{where}.list_price" not in errors
            and line.floor_price is not None
            and line.floor_price > line.list_price
        ):
            errors[f"{where}.floor_price"] = [
                ValidationError("A floor is never above its list price.", code="sale.price_invalid")
            ]
        # The unit sets the size, so the stock that leaves: pumba's kilo on a line of another product would take the
        # wrong product's stock (S2).
        if line.selling_unit.product_id != line.product.pk:
            errors[f"{where}.product"] = [
                ValidationError("This unit sells another product.", code="sale.unit_not_of_product")
            ]
    # The cash named with the rest when it is no amount at all: a Decimal, never a float (rule 3), and finite, as a
    # signalling NaN raises when compared, a server error. Against the total only once the lines are right, below.
    if not isinstance(cash.amount, Decimal) or not cash.amount.is_finite():
        errors["cash"] = [ValidationError("A cash sale is paid in full.", code="sale.paid_not_total")]
    if errors:
        raise ValidationError(errors)
    # Each line's sums, the server's own and as the laptop agreed them. Every input fits its column, but a product of
    # two may not: 20,000,000 kg × 65,000 fits no money column, and line_sums raises. Refused beside the line with a
    # sale's code, as every bug in the laptop's code is, never a server error, which the push would answer with
    # `retry`, and the laptop would send the same sale for ever (SALE-15's review).
    servers: list[LineSums] = []
    for index, line in enumerate(lines):
        try:
            servers.append(line_sums(line.quantity, line.list_price, line.unit_price, step))
        except ValueError:
            errors[f"lines.{index}"] = [
                ValidationError("This line's amounts can't be kept.", code="sale.amount_too_big")
            ]
    if errors:
        raise ValidationError(errors)
    sums = [_agreed(line, server) for line, server in zip(lines, servers, strict=True)]
    try:
        total = sale_totals(sums, Decimal(0)).total
        # The server's own total too, which SALE-15 compares with the laptop's after posting (total_mismatch): checked
        # here, so that comparison can never fail on a sale already kept.
        sale_totals(servers, Decimal(0))
    except ValueError:
        too_big = ValidationError("This sale's total can't be kept.", code="sale.amount_too_big")
        raise ValidationError({"lines": [too_big]}) from None
    if total == 0:
        # Goods given away are a loss with a reason (STK-6), not a sale; and a cash payment of 0 is none (MONEY-1).
        raise ValidationError({"lines": [ValidationError("A sale has something to pay.", code="sale.total_zero")]})
    # Cash only until DEBT-5, so the cash is the whole total: less would be credit, more would be change (MONEY-4).
    if cash.amount != total:
        raise ValidationError({"cash": [ValidationError("A cash sale is paid in full.", code="sale.paid_not_total")]})
    return sums


def _agreed(line: NewLine, server: LineSums) -> LineSums:
    # The line as the laptop agreed it (Jack, SALE-15: B): its total the laptop's, the money that changed hands; its
    # list amount the server's, from the copied list price; the discount what lies between, so list − discount = total
    # holds on the line, as its table asks, even when the two sums differ. Below 0 when the line is above its list
    # price, as SALE-1's is. Plain subtraction of two checked money amounts: exact, never rounded.
    with localcontext(_EXACT):
        discount = server.list_amount - line.line_total
    return LineSums(list_amount=server.list_amount, line_total=line.line_total, discount=discount)


def _whole(value: object, *, above_zero: bool) -> bool:
    # Whole shillings (Jack, 16 Nov 2026), as a Decimal, never a float (rule 3), and within the column (fit_money).
    if not isinstance(value, Decimal) or not value.is_finite() or value != value.to_integral_value():
        return False
    try:
        fit_money(value)
    except ValueError:
        return False
    return value > 0 if above_zero else value >= 0


def _quantity(quantity: object, unit: SellingUnit) -> bool:
    # A quantity above 0 with at most 3 places, whole unless its unit is weighed (02 §9: 2.5 kilo, never 0.35 of a
    # bag), and its base quantity with at most 3 places too: 0.333 of a half-kilo pack is 0.1665 kg, which the stock
    # book can't hold. Refused, never rounded: no rounding rule for quantities is agreed (ADR-0024).
    if not isinstance(quantity, Decimal) or not quantity.is_finite() or quantity <= 0:
        return False
    if not unit.is_weighed and quantity != quantity.to_integral_value():
        return False
    try:
        fit_quantity(quantity)
        with localcontext(_EXACT):
            fit_quantity(quantity * unit.factor)
    except ValueError:
        return False
    return True


def _base_qty(line: NewLine) -> Decimal:
    # What leaves the stock, in the base unit (S2): the bag's 50 kg. With 40 digits, as checked by _quantity above, so
    # the line keeps exactly quantity × size, which its table's rule asks.
    with localcontext(_EXACT):
        return fit_quantity(line.quantity * line.selling_unit.factor)
