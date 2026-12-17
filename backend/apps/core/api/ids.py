"""apps/core/api/ids.py — the checks on an id a client makes for a new row (ADR-0007).

A client makes each new row's id itself, so that a retry can be told apart from a new row
(CreateOnceMixin, apps/core/api/base.py). That works only if every new row gets an id of its own: a UUID
of version 7, which carries the time it was made. Any other UUID is refused, before it can be taken for a
repeat of another row. And an id a row of another shop already holds is found only when the insert is
refused (id_taken), as the guard hides that row from every look before it: the route then answers that the
id is taken, and nothing more (03 §5.4).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models
from rest_framework import serializers


def uuid7_only(value: uuid.UUID) -> None:
    """A serializer validator for a client-made id: refuses any UUID that is not of version 7."""
    # A random UUID (version 4) would still be unique, but scatters the table's index (ADR-0007). The nil
    # UUID, all zeros, is what a careless client sends for every new row, and each one would come back as
    # the first one's repeat, never made.
    if value.version != 7:
        raise serializers.ValidationError("Ids are UUIDv7, made on the device (ADR-0007).", code="id.not_uuid7")


def id_taken(error: IntegrityError, model: type[models.Model]) -> bool:
    """True when the refused insert broke `model`'s primary key: its id was already taken. Used by every route that
    makes a row with the client's id: CreateOnceMixin's creates, and through refusing_a_taken_id the workers' gives
    (PPL-7) and the photos set from an office screen (PPL-9, CAT-8)."""
    # PostgreSQL names the broken rule, and it names a table's primary key "<table>_pkey".
    cause = error.__cause__
    return (
        isinstance(cause, psycopg.errors.UniqueViolation)
        and cause.diag.constraint_name == f"{model._meta.db_table}_pkey"
    )


@contextmanager
def refusing_a_taken_id(model: type[models.Model]) -> Iterator[None]:
    """A write that makes a row with the app's id, outside CreateOnceMixin: a role or a key given (PPL-7), a worker's or
    a product's photo set (PPL-9, CAT-8). An id another shop's row holds is found only by the insert, which PostgreSQL
    refuses on the table's primary key: answered as the id taken, and nothing more about that row (03 §5.4), as
    CreateOnceMixin does. The service's block rolled back with the refusal, so nothing was written. One helper for
    every route, never a copy in each."""
    try:
        yield
    except IntegrityError as refusal:
        if id_taken(refusal, model):
            raise ValidationError({"id": ValidationError("This id is already in use.", code="id.taken")}) from None
        raise
