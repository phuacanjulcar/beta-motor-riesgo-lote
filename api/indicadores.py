"""Fase 8 · Indicadores de la arquitectura calculados con los datos cargados: SM-01, SM-02, SM-03, SM-06. Solo lectura.

Cada indicador se da para los datos IMPORTADOS (los reales del piloto/planilla) y para los SINTÉTICOS (la demo), por separado, y se rotula.
"""
import time
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import trazabilidad
from api.models import EventoLote, GenealogiaLote, ImportFila, Lote

ETAPAS = {f"E{i}" for i in range(1, 8)}
TIPOS_MERMA = {"M1", "M2", "M3", "M4"}
META_SM01_MIN, META_SM02_PCT, META_SM03_PCT, META_SM06_PCT = 35, 85.0, 0.0, 100.0


def _pct(n, d):
    return round(100 * n / d, 1) if d else None


def _lotes(s: Session, importado: bool):
    return list(s.scalars(select(Lote).where(Lote.import_id.is_not(None) if importado else Lote.import_id.is_(None))))


def sm02(s: Session, importado: bool) -> dict:
    """% de pallets cuyo linaje (el pallet y sus ancestros) tiene eventos de las 7 etapas E1–E7. Meta ≥ 85 %."""
    lotes = _lotes(s, importado)
    pallets = [l.lot_id for l in lotes if l.tipo == "PALLET"]
    ids = {l.lot_id for l in lotes}
    padres = defaultdict(set)
    for p, h in s.execute(select(GenealogiaLote.padre, GenealogiaLote.hijo)):
        if h in ids:
            padres[h].add(p)
    etapas = defaultdict(set)
    for lot, et in s.execute(select(EventoLote.lot_id, EventoLote.etapa).where(
            EventoLote.import_id.is_not(None) if importado else EventoLote.import_id.is_(None)).distinct()):
        etapas[lot].add(et)
    completos, incompletos = 0, []
    for p in pallets:
        visto, pila, cubiertas = set(), [p], set()
        while pila:
            x = pila.pop()
            if x in visto:
                continue
            visto.add(x)
            cubiertas |= etapas.get(x, set())
            pila.extend(padres.get(x, ()))
        if ETAPAS <= cubiertas:
            completos += 1
        else:
            incompletos.append(dict(lot_id=p, faltan=sorted(ETAPAS - cubiertas)))
    valor = _pct(completos, len(pallets))
    return dict(id="SM-02", nombre="Pallets con eventos E1–E7 en su linaje", valor=valor, unidad="%", meta=f"≥ {META_SM02_PCT:.0f} %",
                cumple=None if valor is None else valor >= META_SM02_PCT, pallets=len(pallets), completos=completos, incompletos=incompletos[:20])


def sm03(s: Session, importado: bool) -> dict:
    """% de lotes de proceso o pallet que quedaron sin padre (incluye relaciones con un padre inexistente que no se cargaron). Meta 0 %."""
    lotes = [l for l in _lotes(s, importado) if l.tipo in ("PROCESO", "PALLET")]
    con_padre = set(s.scalars(select(GenealogiaLote.hijo)))
    sin_padre = {l.lot_id for l in lotes if l.lot_id not in con_padre}
    relaciones_huerfanas = 0
    if importado:  # relaciones cuyo padre no existe: DQ-02 sobre la hoja Genealogia (no se cargan, pero el hijo quedó huérfano)
        for f in s.scalars(select(ImportFila).where(ImportFila.hoja == "Genealogia", ImportFila.estado == "NO_CARGADA")):
            if any(h["regla"] == "DQ-02" for h in f.hallazgos):
                relaciones_huerfanas += 1
                hijo = (f.clave or "").split(">")[-1]
                if hijo:
                    sin_padre.add(hijo)
    valor = _pct(len(sin_padre), len(lotes)) if lotes else None
    return dict(id="SM-03", nombre="Lotes de proceso o pallet sin padre (huérfanos)", valor=valor, unidad="%", meta="0 %",
                cumple=None if valor is None else valor <= META_SM03_PCT, huerfanos=len(sin_padre), lotes=len(lotes),
                relaciones_huerfanas=relaciones_huerfanas, lista=sorted(sin_padre)[:20])


def sm06(s: Session) -> dict:
    """% de mermas (eventos con merma_kg) que traen etapa E1–E7 y tipo M1–M4. Meta 100 %. Solo hay mermas medidas en datos importados."""
    evs = list(s.scalars(select(EventoLote).where(EventoLote.merma_kg.is_not(None), EventoLote.import_id.is_not(None))))
    ok = [e for e in evs if e.etapa in ETAPAS and (e.tipo_merma or "").upper() in TIPOS_MERMA]
    valor = _pct(len(ok), len(evs))
    return dict(id="SM-06", nombre="Mermas asignadas a etapa y tipo", valor=valor, unidad="%", meta="100 %",
                cumple=None if valor is None else valor >= META_SM06_PCT, mermas=len(evs), completas=len(ok),
                sin_tipo=[e.event_id for e in evs if e not in ok][:20])


def sm01(s: Session, muestra: int = 5) -> dict:
    """Tiempo REAL de reconstruir el historial (linaje, eventos, contenedor, cadena de frío) de varios pallets. Meta ≤ 35 min."""
    importados = list(s.scalars(select(Lote).where(Lote.tipo == "PALLET", Lote.import_id.is_not(None)).order_by(Lote.codigo_local).limit(muestra)))
    base = importados or list(s.scalars(select(Lote).where(Lote.tipo == "PALLET").order_by(Lote.lot_id).limit(muestra)))
    tiempos = []
    for l in base:
        t0 = time.perf_counter()
        trazabilidad.completa(s, l)
        tiempos.append(1000 * (time.perf_counter() - t0))
    meta_ms = META_SM01_MIN * 60_000
    maximo = round(max(tiempos), 1) if tiempos else None
    return dict(id="SM-01", nombre="Tiempo de reconstrucción del historial de un lote", valor=maximo, unidad="ms (peor de la muestra)",
                meta=f"≤ {META_SM01_MIN} min", cumple=None if maximo is None else maximo <= meta_ms, muestra=len(tiempos),
                promedio_ms=round(sum(tiempos) / len(tiempos), 1) if tiempos else None, origen="pallets importados" if importados else "pallets sintéticos")


def todos(s: Session) -> dict:
    n_imp = s.scalar(select(func.count()).select_from(Lote).where(Lote.import_id.is_not(None)))
    return {
        "SM-01": sm01(s),
        "SM-02": dict(importados=sm02(s, True), sinteticos=sm02(s, False)),
        "SM-03": dict(importados=sm03(s, True), sinteticos=sm03(s, False)),
        "SM-06": sm06(s),
        "hay_importados": bool(n_imp),
    }
