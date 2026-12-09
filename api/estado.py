"""Fase 4 · Estado de Calidad EFECTIVO, solo lectura (PR-06 · GR-04..GR-06 · DO-04 · GAP-D02).

La app nunca decide ni cambia el estado de Calidad: lo decide STK-04 fuera de ella y aquí solo se MUESTRA.
Reglas (una sola implementación, la usan las pantallas y la evaluación DQ-07/GR-07):
- Estado propio de un lote = su última decisión con autoridad (decidido_rol STK-04 e instante). Si no hay ninguna: PENDIENTE.
  Una decisión de otro rol (p. ej. LIBERADO por STK-05) se conserva y se muestra, pero NO cuenta (DQ-04).
- HOLD heredado: todo descendiente (SPLIT/MERGE, y por tanto sus cajas) de un lote en HOLD queda en HOLD mientras no tenga una
  decisión PROPIA de STK-04 posterior al HOLD del ancestro. Una liberación anterior, o de otro rol, no lo libera.
- RECHAZADO propio no se pisa con un HOLD heredado (es más grave); lo demás, sí.
"""
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import GenealogiaLote, Lote, ResultadoCalidad

ESTADOS = ("PENDIENTE", "HOLD", "LIBERADO", "RECHAZADO")


def es_valida(r: ResultadoCalidad) -> bool:
    """Decisión con autoridad de Calidad (DQ-04)."""
    return r.decidido_rol == "STK-04" and r.decidido_en is not None


@dataclass
class Analisis:
    decisiones: dict = field(default_factory=lambda: defaultdict(list))  # lot_id → [ResultadoCalidad] (todas, válidas o no)
    hijos: dict = field(default_factory=lambda: defaultdict(list))
    retenido: dict = field(default_factory=dict)  # lot_id → lote HOLD del que hereda (o él mismo si es HOLD propio)
    indebidas: list = field(default_factory=list)  # (descendiente, origen, decisión LIBERADO sin autoridad) → DQ-07

    def ultima_valida(self, lot):
        return max((r for r in self.decisiones.get(lot, []) if es_valida(r)), key=lambda r: (r.version, r.decidido_en), default=None)


def analizar(s: Session, import_id: str | None = None, solo_importado: bool = False) -> Analisis:
    """import_id: limita a una importación; solo_importado: todas las importaciones (sin los datos sintéticos); ninguno: toda la base."""
    def alcance(col):
        return [col == import_id] if import_id else [col.is_not(None)] if solo_importado else []

    a = Analisis()
    for p, h in s.execute(select(GenealogiaLote.padre, GenealogiaLote.hijo).where(*alcance(GenealogiaLote.import_id))):
        a.hijos[p].append(h)
    for r in s.scalars(select(ResultadoCalidad).where(*alcance(ResultadoCalidad.import_id))):
        a.decisiones[r.lot_id].append(r)

    holds = {l: u for l in a.decisiones if (u := a.ultima_valida(l)) and u.estado == "HOLD"}
    for origen, u in sorted(holds.items(), key=lambda kv: kv[1].decidido_en):
        a.retenido.setdefault(origen, origen)
        pila, visto = list(a.hijos.get(origen, [])), set()
        while pila:
            d = pila.pop()
            if d in visto:
                continue
            visto.add(d)
            propia = a.ultima_valida(d)
            if propia is not None and propia.decidido_en > u.decidido_en:
                continue  # Calidad decidió después sobre este lote: ya no hereda (ni lo que cuelga de él)
            a.retenido.setdefault(d, origen)
            indebida = [r for r in a.decisiones.get(d, []) if r.estado == "LIBERADO" and not es_valida(r)]
            if indebida:
                a.indebidas.append((d, origen, indebida[0]))
            pila.extend(a.hijos.get(d, []))
    return a


def _nombre(l: Lote | None, lot_id: str) -> dict:
    return dict(lot_id=lot_id, alias_id=l.alias_id if l else None, codigo_local=l.codigo_local if l else None)


def estado_de(a: Analisis, lot: str, lotes: dict | None = None) -> dict:
    """Estado de Calidad efectivo de un lote. Solo lectura."""
    propia = a.ultima_valida(lot)
    origen = a.retenido.get(lot)
    heredado = origen is not None and origen != lot
    if propia is not None and propia.estado == "RECHAZADO":
        heredado = False
    if heredado:
        efectivo = "HOLD"
    else:
        efectivo = propia.estado if propia else "PENDIENTE"
    sin_autoridad = [r for r in a.decisiones.get(lot, []) if not es_valida(r)]
    return dict(
        estado=efectivo, heredado=heredado, estado_propio=propia.estado if propia else None,
        hereda_de=_nombre((lotes or {}).get(origen), origen) if heredado else None,
        qa_id=propia.qa_id if propia else None, decidido_por=propia.decidido_por if propia else None,
        decidido_en=propia.decidido_en if propia else None, version=propia.version if propia else None,
        decisiones_sin_autoridad=[dict(qa_id=r.qa_id, estado=r.estado, decidido_por=r.decidido_por) for r in sin_autoridad],
        explicacion=(
            f"HOLD heredado de {origen}: un ancestro está en HOLD y Calidad (STK-04) aún no decidió sobre este lote."
            + (" Hay una liberación sin autoridad de Calidad que no cuenta." if sin_autoridad else "")
            if heredado else
            "Sin decisión de Calidad (STK-04) todavía." if propia is None else
            f"Decidido por {propia.decidido_por} (STK-04), versión {propia.version}."),
    )


def estados(s: Session, lot_ids: list[str]) -> dict[str, dict]:
    """Estado efectivo de varios lotes (toda la base: sintéticos sin decisión salen PENDIENTE)."""
    a = analizar(s)
    necesarios = set(lot_ids) | set(a.retenido.values())
    lotes = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.lot_id.in_(necesarios)))} if necesarios else {}
    return {l: estado_de(a, l, lotes) for l in lot_ids}
