"""Fase 5 · Trazabilidad completa (C1–C7 · GAP-B01, B02, A02, D01 · GR-03 · SM-01). Solo lectura.

Todo se calcula sobre lo que ya está guardado (genealogía DO-03, eventos DO-02, lecturas DO-05, contenedores DO-06); nada se escribe.
"""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import (Alerta, Contenedor, EventoLote, ExcepcionOperativa, GenealogiaLote, LecturaTemperatura, Lote)

UMBRAL_C = 2.0  # [DE] regla de umbral del prompt: > 2,0 °C durante ≥ 15 min en CAMARA/CONTENEDOR (la regla activa llega en la Fase 6)
PASO_MAX_MIN = 30  # una lectura "cubre" como máximo 30 min hasta la siguiente (para no inflar los huecos)
ETAPAS = ["E1", "E2", "E3", "E4", "E5", "E6", "E7"]
SM01_OBJETIVO_MIN = 35


def _ref(l: Lote) -> dict:
    return dict(lot_id=l.lot_id, alias_id=l.alias_id, codigo_local=l.codigo_local, tipo=l.tipo, etapa_actual=l.etapa_actual, kg=l.kg)


def _recorrer(s: Session, lot_id: str, hacia_arriba: bool) -> list[dict]:
    """Ancestros (hacia_arriba) o descendientes de un lote, todos los niveles. Cada uno trae la arista por la que se llegó (GR-03)."""
    vistos, salida, frontera, nivel = {lot_id}, [], [lot_id], 0
    while frontera:
        nivel += 1
        col_ref, col_otro = (GenealogiaLote.hijo, GenealogiaLote.padre) if hacia_arriba else (GenealogiaLote.padre, GenealogiaLote.hijo)
        filas = s.execute(select(GenealogiaLote).where(col_ref.in_(frontera))).scalars().all()
        siguiente = []
        for g in filas:
            otro = g.padre if hacia_arriba else g.hijo
            cerca = g.hijo if hacia_arriba else g.padre  # el lote de la frontera al que está unido
            if otro in vistos:
                continue
            vistos.add(otro)
            siguiente.append(otro)
            salida.append(dict(lot_id=otro, nivel=nivel, relacion=g.tipo, event_id=g.event_id, kg_aportado=g.kg_aportado, unido_a=cerca))
        frontera = siguiente
    lotes = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.lot_id.in_([x["lot_id"] for x in salida])))} if salida else {}
    return [dict(x, **_ref(lotes[x["lot_id"]])) for x in salida if x["lot_id"] in lotes]


def _minutos_sobre_umbral(serie: list[tuple]) -> float:
    """serie = [(instante, °C)] ordenada. Tiempo con el promedio de los sensores por encima del umbral (cada lectura cubre hasta la siguiente)."""
    por_t = defaultdict(list)
    for t, v in serie:
        por_t[t].append(v)
    ts = sorted(por_t)
    total = 0.0
    for a, b in zip(ts, ts[1:]):
        if sum(por_t[a]) / len(por_t[a]) > UMBRAL_C:
            total += min((b - a).total_seconds() / 60, PASO_MAX_MIN)
    return round(total, 1)


def _tramo(zona, punto, desde, hasta, lecs, fuente) -> dict:
    validas = [l for l in lecs if l.valor_c is not None and l.estado == "OK"]
    return dict(
        zona=zona, punto=punto, desde=desde, hasta=hasta, fuente=fuente, lecturas=len(lecs), validas=len(validas),
        minimo=min((l.valor_c for l in validas), default=None), maximo=max((l.valor_c for l in validas), default=None),
        minutos_sobre_umbral=_minutos_sobre_umbral([(l.ocurrido_en, l.valor_c) for l in validas]) if validas else None,
        umbral_c=UMBRAL_C, equipos=sorted({l.equipo_id for l in lecs}), hora_sin_zona=sum(1 for l in lecs if l.hora_sin_zona))


def _zona_del_evento(e: EventoLote) -> str | None:
    if e.contenedor_id:
        return "CONTENEDOR"
    marca = f"{e.punto or ''} {e.tipo_evento or ''}".upper()
    if "TUN" in marca:
        return "TUNEL"
    if "CAM" in marca:
        return "CAMARA"
    return None


def cadena_frio_pallet(s: Session, p: Lote) -> dict:
    """Recorrido en frío de un pallet: túnel → cámara → contenedor (mín, máx, minutos sobre el umbral) y sus alertas."""
    propias = s.scalars(select(LecturaTemperatura).where(LecturaTemperatura.lot_id == p.lot_id).order_by(LecturaTemperatura.ocurrido_en)).all()
    tramos = []
    if propias:  # datos con lote asignado (sintéticos): una lectura ya sabe de qué pallet es
        for zona in ("TUNEL", "CAMARA", "CONTENEDOR"):
            ls = [l for l in propias if (l.zona or l.punto) == zona]
            if ls:
                tramos.append(_tramo(zona, ls[0].punto, ls[0].ocurrido_en, ls[-1].ocurrido_en, ls, "lecturas con lote"))
    else:  # lecturas importadas: no traen lote; se deduce por los eventos de túnel/cámara/contenedor del pallet [DE]
        evs = s.scalars(select(EventoLote).where(EventoLote.lot_id == p.lot_id, EventoLote.etapa.in_(("E6", "E7")))
                        .order_by(EventoLote.ocurrido_en)).all()
        zonas = [(e, z) for e in evs if (z := _zona_del_evento(e))]
        for i, (e, zona) in enumerate(zonas):
            fin = zonas[i + 1][0].ocurrido_en if i + 1 < len(zonas) and zona != "CONTENEDOR" else None
            q = select(LecturaTemperatura).where(LecturaTemperatura.ocurrido_en >= e.ocurrido_en)
            q = q.where(LecturaTemperatura.contenedor_id == e.contenedor_id) if zona == "CONTENEDOR" else q.where(LecturaTemperatura.punto == e.punto)
            if fin is not None:
                q = q.where(LecturaTemperatura.ocurrido_en < fin)
            ls = s.scalars(q.order_by(LecturaTemperatura.ocurrido_en)).all()
            tramos.append(_tramo(zona, e.contenedor_id if zona == "CONTENEDOR" else e.punto, e.ocurrido_en, fin or (ls[-1].ocurrido_en if ls else None),
                                 ls, "deducido de los eventos E6/E7 [DE]"))
    alertas = [dict(tipo=a.tipo, origen=a.origen, descripcion=a.descripcion, fecha_hora=a.fecha_hora, estado=a.estado)
               for a in s.scalars(select(Alerta).where(Alerta.lot_id == p.lot_id).order_by(Alerta.alerta_id))]
    excepciones = [dict(excepcion_id=x.excepcion_id, tipo=x.tipo, ocurrido_en=x.ocurrido_en, estado=x.estado, detalle=x.detalle)
                   for x in s.scalars(select(ExcepcionOperativa).where(ExcepcionOperativa.lot_id == p.lot_id))]
    return dict(pallet=_ref(p), tramos=tramos, alertas=alertas, excepciones=excepciones, tiene_lecturas=any(t["lecturas"] for t in tramos))


def completa(s: Session, lote: Lote) -> dict:
    ancestros = _recorrer(s, lote.lot_id, True)
    descendientes = _recorrer(s, lote.lot_id, False)
    ids = [lote.lot_id] + [x["lot_id"] for x in ancestros] + [x["lot_id"] for x in descendientes]
    nombres = {lote.lot_id: lote.codigo_local or lote.alias_id or lote.lot_id,
               **{x["lot_id"]: x["codigo_local"] or x["alias_id"] or x["lot_id"] for x in ancestros + descendientes}}

    # cosechas de origen con los kg que aportan al lote siguiente (GR-02 / GR-03)
    cosechas = [dict(x) for x in ancestros if x["tipo"] == "COSECHA"]
    if lote.tipo == "COSECHA":
        cosechas = [dict(_ref(lote), nivel=0, relacion=None, kg_aportado=None, unido_a=None, event_id=None)]

    eventos = s.scalars(select(EventoLote).where(EventoLote.lot_id.in_(ids)).order_by(EventoLote.ocurrido_en)).all()
    linea = [dict(event_id=e.event_id, lot_id=e.lot_id, lote=nombres.get(e.lot_id), etapa=e.etapa, tipo_evento=e.tipo_evento,
                  ocurrido_en=e.ocurrido_en, rol=e.rol_responsable, fuente=e.fuente, punto=e.punto, contenedor_id=e.contenedor_id,
                  merma_kg=e.merma_kg, tipo_merma=e.tipo_merma) for e in eventos]
    cubiertas = sorted({e.etapa for e in eventos})

    # contenedor y destino: del lote, de sus descendientes y de los eventos E7 del linaje (cosecha → pallet → contenedor)
    cids = {l.contenedor_id for l in s.scalars(select(Lote).where(Lote.lot_id.in_(ids))) if l.contenedor_id} | {e.contenedor_id for e in eventos if e.contenedor_id}
    contenedores = [dict(contenedor_id=c.contenedor_id, destino=c.destino, booking=c.booking, fecha_despacho=c.fecha_hora,
                         termoregistros=c.termoregistros)
                    for c in s.scalars(select(Contenedor).where(Contenedor.contenedor_id.in_(cids)))] if cids else []

    tiene_padre = bool(s.scalar(select(GenealogiaLote.id).where(GenealogiaLote.hijo == lote.lot_id).limit(1)))
    huerfano = lote.tipo in ("PROCESO", "PALLET") and not tiene_padre
    pallets = [lote] if lote.tipo == "PALLET" else list(s.scalars(select(Lote).where(
        Lote.lot_id.in_([x["lot_id"] for x in descendientes if x["tipo"] == "PALLET"][:10])).order_by(Lote.codigo_local)))
    return dict(
        ancestros=ancestros, descendientes=descendientes, cosechas_origen=cosechas, linea_tiempo=linea,
        etapas=dict(cubiertas=cubiertas, faltantes=[e for e in ETAPAS if e not in cubiertas], completo=len(cubiertas) == len(ETAPAS)),
        contenedores=contenedores,
        huerfano=dict(es=huerfano, regla="DQ-02" if huerfano else None,
                      motivo=f"El lote {lote.tipo} {nombres[lote.lot_id]} no tiene lote padre en la genealogía: la relación venía con un padre inexistente "
                             "o no se informó (DQ-02)." if huerfano else None),
        cadena_frio=[cadena_frio_pallet(s, p) for p in pallets],
    )


def sm01(segundos: float) -> dict:
    """SM-01: reconstruir el historial de un lote en ≤ 35 min. Aquí se muestra el tiempo REAL de esta consulta."""
    ms = round(segundos * 1000, 1)
    return dict(ms=ms, objetivo_min=SM01_OBJETIVO_MIN, cumple=ms <= SM01_OBJETIVO_MIN * 60_000)
