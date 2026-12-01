"""apps/catalog/tests/sql_by_hand.py — writing a row the way SQL typed by hand does, for the catalog's tests (CAT-2).

Django checks a value before it sends it: it refuses NaN ("not a number") even on a plain save(), so a test that saves
through Django never reaches the database's own rules with one. insert_copy writes a copy of a saved row straight into
its table, with the changes given, in one INSERT … SELECT: no part of Django looks at the values, so the table's rules
are the only ones left, the last guard (03 §5.6).
"""

from typing import Any

from django.db import connection
from django.db.models import Model


def insert_copy(row: Model, **changes: Any) -> None:
    """Insert a copy of `row`, saved already, with `changes` by column name ("factor", "product_id"): give a new "id",
    and whatever the table's unique rules need. The table and column names come from our own models, never from
    outside, so building the SQL with them is safe; the values go as parameters."""
    table = connection.ops.quote_name(row._meta.db_table)
    # Every concrete field has its column (only a field with no column of its own, which these tables have none of,
    # would give None).
    columns = [field.column for field in row._meta.concrete_fields if field.column is not None]
    picked: list[str] = []
    values: list[Any] = []
    for column in columns:
        if column in changes:
            picked.append("%s")
            values.append(changes[column])
        else:
            picked.append(connection.ops.quote_name(column))
    names = ", ".join(connection.ops.quote_name(column) for column in columns)
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO {table} ({names}) SELECT {', '.join(picked)} FROM {table} WHERE id = %s",
            [*values, row.pk],
        )
