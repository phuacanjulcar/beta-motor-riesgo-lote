"""Rutas de calidad del dato (Fase 3). Solo lectura: informan, no corrigen (PR-06)."""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from api import dq
from api.db import get_session
from api.models import Importacion
from api.seguridad import usuario_actual

router = APIRouter(tags=["calidad del dato"])


def _evaluar(s: Session, import_id: str | None) -> dict:
    if import_id and not s.get(Importacion, import_id):
        raise HTTPException(404, "Importación no encontrada")
    return dq.evaluar(s, import_id)


@router.get("/dq")
def resumen(import_id: str | None = None, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Una fila por regla (DQ-01..DQ-07, GR-07): CUMPLE · CON_HALLAZGOS · SIN_DATOS, con cuántos hallazgos y cuántos registros afecta."""
    r = _evaluar(s, import_id)
    return dict(alcance=r["alcance"], reglas=r["reglas"], total_hallazgos=r["total_hallazgos"])


@router.get("/dq/hallazgos")
def hallazgos(import_id: str | None = None, regla: str | None = None, hoja: str | None = None,
              page: int = Query(1, ge=1), size: int = Query(100, ge=1, le=500),
              s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """El detalle: regla, objeto, hoja y fila del Excel, referencia (ID) y qué pasó."""
    items = [h for h in _evaluar(s, import_id)["hallazgos"]
             if (not regla or h["regla"] == regla.upper()) and (not hoja or h["hoja"] == hoja)]
    return dict(total=len(items), page=page, size=size, items=items[(page - 1) * size: page * size])


@router.get("/dq/export.csv")
def exportar(import_id: str | None = None, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Todos los hallazgos en CSV (UTF-8 con BOM, para abrirlo directo en Excel)."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["regla", "objeto", "hoja", "fila", "fila_hasta", "cantidad", "referencia", "estado", "detalle"])
    for h in _evaluar(s, import_id)["hallazgos"]:
        w.writerow([h["regla"], h["objeto"], h["hoja"], h["fila"], h["fila_hasta"] or "", h["cantidad"], h["referencia"],
                    h["estado"], h["detalle"]])
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="calidad_del_dato.csv"'})
