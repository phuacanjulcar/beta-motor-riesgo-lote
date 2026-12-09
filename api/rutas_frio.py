"""Fase 6 · Cadena de frío: puntos, series con marcas de AI-M01, puntajes de AI-M02, alertas. Solo lectura salvo el recálculo (derivado).

Nada de aquí cambia el estado de Calidad ni pone lotes en HOLD (PR-06): son avisos sobre la temperatura de un punto.
"""
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import frio
from api.db import get_session
from api.models import ExcepcionOperativa, LecturaScore
from api.seguridad import requiere, usuario_actual
from ml import m02

router = APIRouter(tags=["cadena de frío"])
MARCAS = ("imposible", "salto_imposible", "hora_sin_zona", "silencio", "sin_dato")
NOMBRE_MARCA = dict(imposible="VALOR_IMPOSIBLE", salto_imposible="SALTO_IMPOSIBLE", hora_sin_zona="HORA_SIN_ZONA", silencio="SILENCIO", sin_dato="SIN_DATO")


def _alerta(e: ExcepcionOperativa) -> dict:
    return dict(alerta_id=e.excepcion_id, tipo=e.tipo, origen=e.origen, punto=e.punto, zona=e.zona, alertado_en=e.ocurrido_en, inicio=e.inicio,
                fin=e.fin, valor_max=e.valor_max, explicacion=e.detalle, model_version=e.model_version, estado=e.estado,
                ml_anticipo_min=e.ml_anticipo_min, lotes_presentes=e.lotes_presentes or [])


@router.get("/frio/puntos")
def puntos(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    df = frio.cargar(s)
    alertas = list(s.scalars(select(ExcepcionOperativa).where(ExcepcionOperativa.origen.in_(frio.ORIGENES_DERIVADOS))))
    items = []
    for (punto, zona), g in (df.groupby(["punto", "zona"]) if len(df) else []):
        items.append(dict(
            punto=punto, zona=zona, equipos=sorted(g["equipo"].unique()), lecturas=len(g), desde=g["fecha_hora"].min().isoformat(),
            hasta=g["fecha_hora"].max().isoformat(), minimo=float(g["valor"].min()), maximo=float(g["valor"].max()),
            marcas={NOMBRE_MARCA[m]: int(g[m].sum()) for m in MARCAS}, umbral_aplica=zona in frio.ZONAS_UMBRAL,
            alertas=sum(1 for a in alertas if a.punto == punto)))
    return dict(items=sorted(items, key=lambda x: (x["zona"], x["punto"])), m02=frio.estado_m02(s), umbral_c=frio.UMBRAL_C,
                umbral_min=frio.MIN_UMBRAL, aviso="Solo lecturas importadas. Las alertas no cambian el estado de Calidad.")


@router.get("/frio/serie")
def serie(punto: str, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    df = frio.cargar(s)
    g = df[df["punto"] == punto] if len(df) else df
    if g.empty:
        raise HTTPException(404, "Punto sin lecturas importadas")
    zona = g["zona"].iloc[0]
    sensores = []
    for eq, h in g.groupby("equipo"):
        h = h.sort_values("fecha_hora")
        sensores.append(dict(equipo=eq, lecturas=[dict(t=t.isoformat(), v=None if pd.isna(v) else float(v),
                                                       marcas=[NOMBRE_MARCA[m] for m in MARCAS if r[m]])
                                                  for t, v, r in zip(h["fecha_hora"], h["valor"], h.to_dict("records"))]))
    mediana = m02.mediana_por_instante(g)
    puntajes = {p.instante: p for p in s.scalars(select(LecturaScore).where(LecturaScore.punto == punto, LecturaScore.model_version == m02.MODEL_VERSION))}
    agregada = [dict(t=t.isoformat(), v=float(v), score=getattr(puntajes.get(t.to_pydatetime()), "score", None),
                     base=getattr(puntajes.get(t.to_pydatetime()), "base_c", None)) for t, v in zip(mediana["fecha_hora"], mediana["valor"])]
    alertas = [_alerta(a) for a in s.scalars(select(ExcepcionOperativa).where(ExcepcionOperativa.punto == punto, ExcepcionOperativa.origen.in_(frio.ORIGENES_DERIVADOS))
                                              .order_by(ExcepcionOperativa.ocurrido_en))]
    return dict(punto=punto, zona=zona, umbral_c=frio.UMBRAL_C if zona in frio.ZONAS_UMBRAL else None, umbral_min=frio.MIN_UMBRAL,
                sensores=sensores, mediana=agregada, alertas=alertas, m02=frio.estado_m02(s),
                nota="Las marcas (AI-M01) señalan lecturas sospechosas; el valor medido nunca se modifica.")


@router.get("/frio/alertas")
def alertas(punto: str | None = None, tipo: str | None = None, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
            s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    q = select(ExcepcionOperativa).where(ExcepcionOperativa.origen.in_(frio.ORIGENES_DERIVADOS))
    if punto:
        q = q.where(ExcepcionOperativa.punto == punto)
    if tipo:
        q = q.where(ExcepcionOperativa.tipo == tipo.upper())
    filas = s.scalars(q.order_by(ExcepcionOperativa.ocurrido_en)).all()
    return dict(total=len(filas), items=[_alerta(a) for a in filas[(page - 1) * size: page * size]], m02=frio.estado_m02(s))


@router.post("/frio/recalcular")
def recalcular(s: Session = Depends(get_session), _u=Depends(requiere("data_steward", "calidad"))):
    """Recalcula marcas, regla de umbral, AI-M02 y alertas (todo derivado de las lecturas). No toca el estado de Calidad."""
    return frio.recalcular(s)
