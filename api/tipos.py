"""Tipo de columna para instantes: timestamptz en PostgreSQL; en cualquier base siempre entrega datetimes con zona (UTC).

Rechaza datetimes sin zona (DQ-03 / T-STD-06): quien importe datos debe resolver la zona y, si no puede, marcar la fila
(HORA_SIN_ZONA) en lugar de guardarla como si fuera UTC.
"""
from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator

from api.tiempo import UTC


class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError(f"Instante sin zona horaria: {value!r} (se exige ISO 8601 con zona)")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
