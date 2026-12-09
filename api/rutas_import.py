"""Rutas de importación (Fase 2): plantilla vacía, carga de Excel/CSV, historial y hallazgos. Solo el Data Steward importa."""
import os

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_session
from api import frio
from api.importador import ErrorImportacion, importar
from api.models import ImportFila, Importacion
from api.seguridad import requiere, usuario_actual

router = APIRouter(tags=["importación"])
PLANTILLA = os.path.join(os.path.dirname(__file__), "plantillas", "Beta_Captura_Diaria_PLANTILLA.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/import/plantilla")
def descargar_plantilla(_u=Depends(usuario_actual)):
    """La plantilla vacía de captura diaria (8 hojas DO-01..DO-08 + Instrucciones). Se importa tal cual, sin datos."""
    return FileResponse(PLANTILLA, media_type=XLSX, filename="Beta_Captura_Diaria_PLANTILLA.xlsx")


@router.post("/import")
def importar_archivos(archivos: list[UploadFile] = File(...), s: Session = Depends(get_session),
                      u=Depends(requiere("data_steward"))):
    """Un .xlsx (hojas Lotes, Eventos, Genealogia, Calidad, Lecturas, Contenedores, CodigosSinVincular, Excepciones)
    o un .csv por hoja. Toda fila queda registrada; las que fallan reglas duras se reportan y no pasan a las tablas."""
    try:
        r = importar(s, [(a.filename or "archivo", a.file.read()) for a in archivos], u["sub"])
    except ErrorImportacion as e:
        raise HTTPException(422, str(e))
    if not r.get("sin_datos") and not r.get("repetido"):
        try:  # Fase 6: marcas, regla de umbral y AI-M02 sobre las lecturas nuevas; un fallo aquí nunca estropea la importación
            r["cadena_frio"] = frio.recalcular(s)
        except Exception as e:  # noqa: BLE001
            s.rollback()
            r["cadena_frio"] = dict(error=f"{type(e).__name__}: {e}")
    return r


@router.get("/import")
def historial(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    filas = s.scalars(select(Importacion).order_by(Importacion.importado_en.desc()).limit(50)).all()
    return dict(items=[dict(import_id=i.import_id, archivo=i.archivo, importado_por=i.importado_por, importado_en=i.importado_en,
                            estado=i.estado, totales=i.resumen.get("totales"), hallazgos_por_regla=i.resumen.get("hallazgos_por_regla"))
                       for i in filas])


@router.get("/import/{import_id}")
def detalle(import_id: str, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    i = s.get(Importacion, import_id)
    if not i:
        raise HTTPException(404, "Importación no encontrada")
    return dict(i.resumen, import_id=i.import_id, importado_por=i.importado_por, importado_en=i.importado_en, repetido=False)


@router.get("/import/{import_id}/hallazgos")
def hallazgos(import_id: str, hoja: str | None = None, regla: str | None = None, solo_no_cargadas: bool = False,
              page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=500),
              s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Un renglón por hallazgo: regla, hoja, fila de Excel, clave y detalle. Referencia para el reporte de calidad del dato."""
    if not s.get(Importacion, import_id):
        raise HTTPException(404, "Importación no encontrada")
    q = select(ImportFila).where(ImportFila.import_id == import_id, ImportFila.estado.in_(("MARCADA", "NO_CARGADA")))
    if hoja:
        q = q.where(ImportFila.hoja == hoja)
    if solo_no_cargadas:
        q = q.where(ImportFila.estado == "NO_CARGADA")
    items = [dict(hoja=f.hoja, fila=f.fila, clave=f.clave, estado=f.estado, regla=h["regla"], detalle=h["detalle"],
                  bloquea=h.get("bloquea"))
             for f in s.scalars(q.order_by(ImportFila.hoja, ImportFila.fila)) for h in f.hallazgos
             if not regla or h["regla"] == regla.upper()]
    return dict(total=len(items), page=page, size=size, items=items[(page - 1) * size: page * size])
