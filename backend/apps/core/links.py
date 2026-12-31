"""apps/core/links.py — generic links: a row of one of several tables, named by a short type code and its UUID
(02 §1, 03 §5.1).

Most links point at one table, and are foreign keys: a side's stock location points at a side. A few can
point at a row of many tables: a flag's subject (a drawer's day, a stock count, a sale...), an audit line's
subject (a staff member's job), and, later, a ledger row's source. Such a link is stored as two columns: a
short code that says which table ("sale"), and the row's UUID. A code is readable, and the same in every
database. Django's own content types number the tables instead, and the numbers differ from one database to
the next (the laptop, the demo, a restored backup), so a link stored in one would point elsewhere in another.

This file owns the list of codes: `link_type_of(row)` gives a row's code, `load_link(code, id)` loads the
row back, and `table_of(code)` names the table behind a code. It names each table by text ("sales.Sale"),
not by an import: `core` is layer 0 and may not import any app (ADR-0035), and a name is not an import
(03 §5.1).
"""

import uuid

from django.apps import apps

from apps.core.models import ShopScoped

# A code's shape and longest length live in apps/core/type_codes.py, which models.py imports too.

# Code → the table it names, as "app.Model". Only shop tables (ShopScoped): a link is a shop's, and it loads
# through the shop guard.
# A code, once stored in a row, never changes and never names another table: old rows would then point at
# the wrong table, or at none. A table that moves to another app keeps its code; only the text on the right
# changes. Each card adds the tables its links point at, as each card adds its setting keys
# (apps/core/settings_registry.py).
LINK_TYPES: dict[str, str] = {
    # A staff member's job: the audit trail's lines about suspending, bringing back and leaving, and the history of
    # its edits (CTRL-2).
    "staff": "people.StaffMember",
    # A side: the history of its edits, such as a new name (CTRL-2).
    "side": "shops.Side",
    # A payment account and a stock location: the history of their edits, such as a till's new number (CTRL-2).
    "payment_account": "shops.PaymentAccount",
    "stock_location": "shops.StockLocation",
    # A role, a role given to a person, and an extra permission: the history of their edits, such as an owner
    # changing what the shop's Manager may do (PPL-3).
    "role": "people.Role",
    "role_assignment": "people.RoleAssignment",
    "permission_grant": "people.PermissionGrant",
    # A paired device: the history of its edits, such as a new name or a block, and the audit trail's lines about
    # blocking and unblocking it (AUTH-1).
    "device": "people.Device",
    # A dated rule's row, such as next week's late fine: the change log's lines about it, and the bootstrap's list of
    # rules, which devices keep a copy of (SYNC-2). A ledger, so it has no edit history to name it.
    "setting": "shops.Setting",
    # A pushed document's line in the answer log: the flag an invalid document raises names it (SYNC-4). A ledger,
    # so it has no edit history to name it.
    "pushed_document": "sync.PushedDocument",
    # A tap of Ingia or Toka: the unverified_time flag about it, and the change log's line about it (ATT-1). A
    # ledger, so it has no edit history to name it.
    "attendance_event": "staffpay.AttendanceEvent",
    # One worker's day in the book of days: the history of its edits, as a day is worked out again when a tap comes
    # late, a tap is voided, or a job's first or last day is moved (ATT-10).
    "attendance_day": "staffpay.AttendanceDay",
    # Days the shop is closed, such as a funeral: the history of its edits, and the audit trail's lines about cancelling
    # it and moving its last day (ATT-8).
    "closure": "shops.Closure",
    # A photo or file on a record, such as a clock-in photo: the history of its edits, its file arriving and being
    # removed (CTRL-3).
    "attachment": "control.Attachment",
    # A payslip handed out: the signature pinned to it (WAGE-9). A ledger, so it has no edit history to name it.
    "payslip_payment": "staffpay.PayslipPayment",
    # A product and the product on one side: the history of their edits, such as a new name or shelf label, the audit
    # trail's lines about archiving a product and bringing it back, and the change log's lines the laptops pull
    # (CAT-1, CAT-6).
    "product": "catalog.Product",
    "product_side": "catalog.ProductSide",
    # A tag, such as Kupe, and a tag on a product: the history of their edits, such as a new synonym or a tag taken off,
    # and the change log's lines the laptops pull (CAT-1, CAT-6).
    "tag": "catalog.Tag",
    "product_tag": "catalog.ProductTag",
    # A way of selling a product, such as "Mfuko 50 kg": the history of its edits, such as a new name or a new default,
    # and the change log's lines the laptops pull (CAT-2, CAT-6).
    "selling_unit": "catalog.SellingUnit",
    # A selling unit's dated price, such as next week's bag at 67,000: the change log's lines the laptops pull, which
    # switch on its day, offline too (CAT-2, CAT-6). A ledger, so it has no edit history to name it.
    "price": "catalog.Price",
    # One lot of a drug, such as a tick dip's lot LT-2026-07: the history of its edits, such as a mistyped expiry fixed
    # (STK-1).
    "batch": "inventory.Batch",
    # A product's stock total on one shelf, such as pumba's 1,335.5 kg at Vyakula: the change log's lines the laptops
    # pull, so the counter knows what is on the shelf offline (STK-2). It keeps no edit history: the stock book is its
    # history (STK-1).
    "stock_balance": "inventory.StockBalance",
    # One drawer's day (02 §10): the history of its edits, such as an opening that fills a day a payment made, the
    # drawer_conflict flag about it, and the change log's lines the laptops pull, so each knows the drawer is open
    # (CASH-1).
    "drawer_session": "money.DrawerSession",
    # A sale: the stock book's lines it posts name it as their source, and the history of its edits, such as its
    # cancel (SALE-2, SALE-11). No change-log line: no laptop keeps another laptop's sales (03 §6.1).
    "sale": "sales.Sale",
}


class UnknownLinkType(Exception):
    # A bug, not a user's mistake: the code named a row of a table with no code here, or a code with no shop
    # table behind it. Like ShopMismatch (apps/core/tenancy.py), it becomes a server error and a log line,
    # never a message on a screen, so it carries no error code (ADR-0032).
    pass


def link_type_of(row: ShopScoped) -> str:
    """The code a link to `row` is stored with."""
    label = row._meta.label
    codes = [code for code, table in LINK_TYPES.items() if table == label]
    # Exactly one: with none, there is nothing to store; with two, the same row could be stored two ways, and
    # a search for the links to it would find only one of them.
    if not codes:
        raise UnknownLinkType(f"{label} has no type code: add one to LINK_TYPES (apps/core/links.py).")
    if len(codes) > 1:
        raise UnknownLinkType(f"{label} has two type codes in LINK_TYPES: {', '.join(codes)}.")
    return codes[0]


def load_link(type_code: str, row_id: uuid.UUID) -> ShopScoped:
    """The row a link names. Read through the table's guarded manager (ADR-0022), so it needs an open shop
    and finds only that shop's rows: a link to another shop's row raises the table's DoesNotExist, as an id no
    shop has does."""
    return table_of(type_code)._default_manager.get(pk=row_id)


def table_of(type_code: str) -> type[ShopScoped]:
    """The shop table a code names. UnknownLinkType for a code the list doesn't hold, or one that names no shop
    table."""
    label = LINK_TYPES.get(type_code)
    if label is None:
        raise UnknownLinkType(f"{type_code!r} is not a type code in LINK_TYPES (apps/core/links.py).")
    # Asked of Django by name, at run time: this is how `core` reaches a table of a higher layer without
    # importing it.
    try:
        table = apps.get_model(label)
    except LookupError:
        # No such app, or no such table in it: a typo, or a table a card renamed.
        raise UnknownLinkType(f"{type_code!r} names {label!r}, but no app has that table.") from None
    except ValueError:
        # Text that isn't "app.Model" at all.
        raise UnknownLinkType(f'{type_code!r} names {label!r}, which is not written as "app.Model".') from None
    # A table with no `shop` (a User, a Unit) has no guard, so loading through it could read any shop's row.
    if not issubclass(table, ShopScoped):
        raise UnknownLinkType(f"{type_code!r} names {label}, which is not a shop's table.")
    return table
