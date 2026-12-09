"""AI-M03 · sugerencias de correspondencia código local → lot_id (AC-08).

Es un método de similitud por reglas, no un modelo entrenado. Solo PROPONE: nunca crea una correspondencia (DO-07).
La crea el Data Steward al aprobar una candidata (api/rutas_corresp.py).

Confianza (0 a 1) = puntaje_del_código × (0,6 + 0,4 × contexto)
  · puntaje_del_código: el código escrito a mano se normaliza (mayúsculas, sin espacios ni guiones) y se separa en
    prefijo de fundo · n.º de fundo · día-mes · n.º de secuencia (OLM1 1014 J01 → OLM · 1 · 1014 · J1).
    Coincidencia de prefijo 0,40 · fundo 0,15 · día-mes 0,15 · secuencia 0,30. Si el código no tiene esa forma se usa la
    similitud de texto, con tope 0,6.
  · contexto: fundo igual 0,4 · kg cercano 0,4 (0 si difiere ≥ 25 %) · fecha 0,1 (±1 día: 0,05) · variedad 0,1.
Como el código pesa en el producto, un lote que solo coincide en fundo, fecha y variedad no llega al umbral.
"""
import re
from datetime import date
from difflib import SequenceMatcher

MODEL_VERSION = "AI-M03-reglas-v1"
UMBRAL = 0.6
TOP_K = 3
_PAT = re.compile(r"^([A-Z]+?)(\d{1,2})(\d{4})([A-Z]+)(\d+)$")


def normalizar(c: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (c or "").upper())


def partes(c: str | None):
    m = _PAT.match(normalizar(c))
    return (m.group(1), int(m.group(2)), m.group(3), m.group(4), int(m.group(5))) if m else None


def puntaje_codigo(a: str | None, b: str | None) -> float:
    pa, pb = partes(a), partes(b)
    if pa and pb:
        return round(0.40 * (pa[0] == pb[0]) + 0.15 * (pa[1] == pb[1]) + 0.15 * (pa[2] == pb[2]) + 0.30 * (pa[3:] == pb[3:]), 4)
    return round(min(0.6, SequenceMatcher(None, normalizar(a), normalizar(b)).ratio()), 4)


def _kg(a, b) -> float:
    if not a or not b:
        return 0.0
    return max(0.0, 1 - abs(a - b) / max(a, b) / 0.25)


def _fecha(a: date | None, b: date | None) -> float:
    if not a or not b:
        return 0.0
    d = abs((a - b).days)
    return 1.0 if d == 0 else 0.5 if d == 1 else 0.0


def confianza(codigo: dict, lote: dict) -> tuple[float, dict]:
    c = puntaje_codigo(codigo.get("codigo_local"), lote.get("codigo_local"))
    ctx = (0.4 * (bool(codigo.get("fundo")) and codigo.get("fundo") == lote.get("fundo")) + 0.4 * _kg(codigo.get("kg"), lote.get("kg"))
           + 0.1 * _fecha(codigo.get("fecha"), lote.get("fecha")) + 0.1 * (bool(codigo.get("variedad")) and codigo.get("variedad") == lote.get("variedad")))
    return round(c * (0.6 + 0.4 * ctx), 4), dict(codigo=round(c, 2), contexto=round(ctx, 2))


def proponer(codigo: dict, lotes: list[dict], excluir: set[str] = frozenset(), k: int = TOP_K, umbral: float = UMBRAL) -> list[dict]:
    """Hasta k candidatas con confianza ≥ umbral, de mayor a menor. Lista vacía = «sin candidato confiable»."""
    out = []
    for l in lotes:
        if l["lot_id"] in excluir:
            continue
        conf, det = confianza(codigo, l)
        if conf >= umbral:
            out.append(dict(lot_id=l["lot_id"], codigo_local=l.get("codigo_local"), fundo=l.get("fundo"), variedad=l.get("variedad"),
                            kg=l.get("kg"), fecha=l.get("fecha"), confianza=conf, detalle=det))
    out.sort(key=lambda x: (-x["confianza"], x["lot_id"]))
    return out[:k]
