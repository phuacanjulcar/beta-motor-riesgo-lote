"""Tiempo con zona (T-STD-06 / GAP-T04): todo instante se guarda en UTC; Lima (UTC-5, sin horario de verano) solo para mostrar."""
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
LIMA = timezone(timedelta(hours=-5))


def ahora_utc() -> datetime:
    return datetime.now(UTC)
