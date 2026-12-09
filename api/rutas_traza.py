"""Fase 5 · Trazabilidad por contenedor (C1–C7). Solo lectura: de un contenedor a sus lotes de cosecha, y de un lote a sus contenedores."""
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import estado, trazabilidad
from api.db import get_session
from api.models import Contenedor, EventoLote, Lote
from api.seguridad import usuario_actual

router = APIRouter(tags=["trazabilidad"])


@router.get("/contenedores")
def contenedores(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    return dict(items=[dict(contenedor_id=c.contenedor_id, destino=c.destino, booking=c.booking, fecha_despacho=c.fecha_hora)
                       for c in s.scalars(select(Contenedor).order_by(Contenedor.fecha_hora.desc()))])


@router.get("/contenedores/{contenedor_id}")
def contenedor(contenedor_id: str, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Un contenedor → sus pallets → los lotes de cosecha de origen (con kg aportado). Es el camino inverso de GET /lotes/{id}."""
    t0 = time.perf_counter()
    c = s.get(Contenedor, contenedor_id)
    if not c:
        raise HTTPException(404, "Contenedor no encontrado")
    ids = set(s.scalars(select(Lote.lot_id).where(Lote.contenedor_id == contenedor_id))) | \
        set(s.scalars(select(EventoLote.lot_id).where(EventoLote.contenedor_id == contenedor_id)))
    pallets = list(s.scalars(select(Lote).where(Lote.lot_id.in_(ids), Lote.tipo == "PALLET").order_by(Lote.codigo_local, Lote.lot_id)))
    calidad = estado.estados(s, [p.lot_id for p in pallets])
    cosechas, vistos = [], set()
    for p in pallets:
        for a in trazabilidad._recorrer(s, p.lot_id, True):
            if a["tipo"] == "COSECHA" and a["lot_id"] not in vistos:
                vistos.add(a["lot_id"])
                cosechas.append(dict(a, hacia_pallet=p.codigo_local or p.lot_id))
    return dict(
        contenedor=dict(contenedor_id=c.contenedor_id, destino=c.destino, booking=c.booking, fecha_despacho=c.fecha_hora,
                        termoregistros=c.termoregistros, planta=c.planta),
        pallets=[dict(trazabilidad._ref(p), calidad=dict(estado=calidad[p.lot_id]["estado"], heredado=calidad[p.lot_id]["heredado"]))
                 for p in pallets],
        cosechas_origen=cosechas, sm01=trazabilidad.sm01(time.perf_counter() - t0))
