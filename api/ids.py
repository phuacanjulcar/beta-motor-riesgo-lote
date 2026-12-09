"""Identidad del lote (DO-01 / GAP-B01 / DEC-21 / T-STD-08).

lot_id = "<PREFIJO_FUNDO>-<ULID de 26 caracteres>", p. ej. "OLM01-01JABC…": único e inmutable.
Es distinto del codigo_local (lo que se escribe en origen) y del alias_id (el id de la demo anterior, solo para no romper enlaces).
"""
import re
from datetime import datetime

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PREFIJO_FUNDO = {"Olmos": "OLM01", "Pacora": "PAC01", "Jayanca": "JAY01", "Ica": "ICA01"}  # [DE] códigos de fundo asumidos
LOT_ID_RE = re.compile(r"^[A-Z0-9]{3,8}-[0-9A-HJKMNP-TV-Z]{26}$")


def ulid(instante: datetime, aleatorio_80b: int) -> str:
    """ULID (48 bits de tiempo en ms + 80 bits aleatorios) en Crockford base32. El aleatorio lo da quien llama (reproducible)."""
    n = (int(instante.timestamp() * 1000) << 80) | (aleatorio_80b & ((1 << 80) - 1))
    return "".join(CROCKFORD[(n >> (5 * i)) & 31] for i in range(25, -1, -1))


def lot_id(fundo: str, instante: datetime, aleatorio_80b: int) -> str:
    return f"{PREFIJO_FUNDO[fundo]}-{ulid(instante, aleatorio_80b)}"


def es_lot_id(valor: str) -> bool:
    return bool(LOT_ID_RE.match(valor or ""))
