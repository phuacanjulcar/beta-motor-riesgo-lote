"""Fase 6 · Cadena de frío: puntos, series con marcas de AI-M01, puntajes de AI-M02, alertas. Solo lectura salvo el recálculo (derivado).

Nada de aquí cambia el estado de Calidad ni pone lotes en HOLD (PR-06): son avisos sobre la temperatura de un punto.
"""
import csv
import io

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from api import frio
from api.db import get_session
from api.models import ExcepcionOperativa, LecturaScore
from api.seguridad import requiere, usuario_actual
from api.tiempo import ahora_utc
from ml import m02

router = APIRouter(tags=["cadena de frío"])
MARCAS = ("imposible", "salto_imposible", "hora_sin_zona", "silencio", "sin_dato")
NOMBRE_MARCA = dict(imposible="VALOR_IMPOSIBLE", salto_imposible="SALTO_IMPOSIBLE", hora_sin_zona="HORA_SIN_ZONA", silencio="SILENCIO", sin_dato="SIN_DATO")


CAUSAS = {"COMPRESOR": "Compresor", "PUERTA_ABIERTA": "Puerta abierta", "SENSOR": "Sensor", "CARGA_CALIENTE": "Carga caliente", "OTRO": "Otro"}
ROL_DE_CIERRE = {"planta": "STK-03", "calidad": "STK-04"}  # STK-03 Supervisión de Planta cierra; STK-04 Calidad también puede


def _alerta(e: ExcepcionOperativa) -> dict:
    return dict(alerta_id=e.excepcion_id, tipo=e.tipo, origen=e.origen, punto=e.punto, zona=e.zona, alertado_en=e.ocurrido_en, inicio=e.inicio,
                fin=e.fin, valor_max=e.valor_max, explicacion=e.detalle, model_version=e.model_version, estado=e.estado,
                ml_anticipo_min=e.ml_anticipo_min, lotes_presentes=e.lotes_presentes or [],
                cierre=None if e.estado == "ABIERTA" else dict(resultado=e.estado, causa=e.causa, comentario=e.cierre_comentario, cerrada_por=e.cerrada_por,
                                                              rol=e.cerrada_rol, cerrada_en=e.cerrada_en))


def _derivadas(s: Session):
    return select(ExcepcionOperativa).where(ExcepcionOperativa.origen.in_(frio.ORIGENES_DERIVADOS))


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
                umbral_min=frio.MIN_UMBRAL, aviso="Solo lecturas importadas. AI-M02 es un método estadístico robusto, no un modelo entrenado. Las alertas no cambian el estado de Calidad.")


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


# ---------------------------------------------------------------- Fase 7: cierre de alertas (etiquetas) y precisión
class CierreIn(BaseModel):
    resultado: str  # CONFIRMADA | DESCARTADA
    causa: str  # COMPRESOR | PUERTA_ABIERTA | SENSOR | CARGA_CALIENTE | OTRO
    comentario: str | None = None


@router.post("/frio/alertas/{alerta_id}/cierre")
def cerrar(alerta_id: str, body: CierreIn, s: Session = Depends(get_session), u=Depends(requiere("planta", "calidad"))):
    """Las alertas de frío las cierra STK-03 (planta) o, opcionalmente, STK-04 (calidad). Queda la etiqueta con usuario, rol y fecha y no se
    puede cambiar. Cerrar una alerta NO cambia el estado de Calidad de ningún lote (PR-06)."""
    a = s.get(ExcepcionOperativa, alerta_id)
    if not a or a.origen not in frio.ORIGENES_DERIVADOS:
        raise HTTPException(404, "Alerta de frío no encontrada")
    resultado, causa = body.resultado.upper(), body.causa.upper()
    if resultado not in ("CONFIRMADA", "DESCARTADA"):
        raise HTTPException(422, "resultado debe ser CONFIRMADA o DESCARTADA")
    if causa not in CAUSAS:
        raise HTTPException(422, f"causa debe ser una de: {', '.join(CAUSAS)}")
    comentario = (body.comentario or "").strip() or None
    if causa == "OTRO" and not comentario:
        raise HTTPException(422, "Con causa OTRO el comentario es obligatorio")
    if a.estado != "ABIERTA":
        raise HTTPException(409, f"La alerta ya está {a.estado.lower()}: un cierre no se puede cambiar")
    a.estado, a.causa, a.cierre_comentario = resultado, causa, comentario[:300] if comentario else None
    a.cerrada_por, a.cerrada_rol, a.cerrada_en = u["sub"], ROL_DE_CIERRE[u["rol"]], ahora_utc()
    s.commit()
    return _alerta(a)


@router.get("/frio/precision")
def precision(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """precisión = confirmadas / (confirmadas + descartadas), total y por origen (regla de umbral vs AI-M02) y por causa."""
    filas = s.scalars(_derivadas(s)).all()

    def calc(xs):
        c, d = sum(1 for x in xs if x.estado == "CONFIRMADA"), sum(1 for x in xs if x.estado == "DESCARTADA")
        return dict(confirmadas=c, descartadas=d, abiertas=sum(1 for x in xs if x.estado == "ABIERTA"), total=len(xs),
                    precision=round(c / (c + d), 3) if c + d else None)
    return dict(**calc(filas), por_origen={o: calc([x for x in filas if x.origen == o]) for o in frio.ORIGENES_DERIVADOS},
                por_causa={k: sum(1 for x in filas if x.causa == k) for k in CAUSAS},
                nota="Etiquetas humanas de STK-03/STK-04. AI-M02 no se entrena con ellas: hoy solo miden qué tan útiles son sus avisos.")


COLUMNAS_EXPORT = ["alerta_id", "tipo", "origen", "punto", "zona", "alertado_en_utc", "inicio_utc", "fin_utc", "valor_max_c", "ml_anticipo_min",
                   "model_version", "resultado", "causa", "comentario", "etiquetado_por", "rol", "etiquetado_en_utc", "explicacion"]


def _fila_export(a: ExcepcionOperativa) -> list:
    iso = lambda t: t.isoformat() if t else ""  # noqa: E731
    return [a.excepcion_id, a.tipo, a.origen, a.punto, a.zona, iso(a.ocurrido_en), iso(a.inicio), iso(a.fin), a.valor_max, a.ml_anticipo_min,
            a.model_version or "", a.estado, a.causa or "", a.cierre_comentario or "", a.cerrada_por or "", a.cerrada_rol or "", iso(a.cerrada_en),
            a.detalle or ""]


@router.get("/frio/export")
def exportar(formato: str = "csv", solo: str = "etiquetas", s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """solo=etiquetas → alertas ya cerradas (con usuario y fecha); solo=alertas → todas. formato=csv|xlsx."""
    if formato not in ("csv", "xlsx") or solo not in ("etiquetas", "alertas"):
        raise HTTPException(422, "formato: csv|xlsx · solo: etiquetas|alertas")
    q = _derivadas(s)
    if solo == "etiquetas":
        q = q.where(ExcepcionOperativa.estado != "ABIERTA")
    filas = [_fila_export(a) for a in s.scalars(q.order_by(ExcepcionOperativa.ocurrido_en))]
    nombre = f"frio_{solo}.{formato}"
    cab = {"Content-Disposition": f'attachment; filename="{nombre}"'}
    if formato == "csv":
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(COLUMNAS_EXPORT)
        w.writerows(filas)
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers=cab)
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = solo
    ws.append(COLUMNAS_EXPORT)
    for f in filas:
        ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=cab)
