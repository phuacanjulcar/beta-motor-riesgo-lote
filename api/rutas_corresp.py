"""Fase 9 · Correspondencias código local → lot_id (DO-07) con AI-M03 y aprobación humana (HITL).

AI-M03 solo PROPONE hasta 3 candidatas con su confianza. La única forma de crear una ReferenciaLocal (DO-07) es que el DATA_STEWARD
apruebe una candidata aquí (aprobado_por y aprobado_en quedan guardados). Ninguna ruta toca el estado de Calidad (PR-06) ni escribe en OT.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import CodigoSinVincular, Lote, ReferenciaLocal
from api.seguridad import requiere
from api.tiempo import ahora_utc
from ml import m03

router = APIRouter(tags=["correspondencias"])
SOLO_STEWARD = requiere("data_steward")


class AprobarIn(BaseModel):
    lot_id: str


def _candidatos_universo(s: Session) -> list[dict]:
    """Lotes de cosecha cargados por importación que aún no tienen un código local aprobado."""
    ya = set(s.scalars(select(ReferenciaLocal.lot_id)))
    return [dict(lot_id=l.lot_id, codigo_local=l.codigo_local, fundo=l.fundo, variedad=l.variedad, kg=l.kg, fecha=l.fecha_creacion.date())
            for l in s.scalars(select(Lote).where(Lote.tipo == "COSECHA", Lote.import_id.is_not(None))) if l.lot_id not in ya]


def _item(c: CodigoSinVincular, universo: list[dict]) -> dict:
    d = dict(id=c.id, codigo_local=c.codigo_local, fuente=c.fuente, fundo=c.fundo, variedad=c.variedad, fecha=c.fecha, kg=c.kg,
             observacion=c.observacion, estado=c.estado, resuelto_por=c.resuelto_por, resuelto_en=c.resuelto_en,
             lot_id_aprobado=c.lot_id_aprobado, confianza=c.confianza)
    if c.estado == "PENDIENTE":
        d["candidatos"] = m03.proponer(dict(codigo_local=c.codigo_local, fundo=c.fundo, variedad=c.variedad, fecha=c.fecha, kg=c.kg), universo)
        d["sin_candidato_confiable"] = not d["candidatos"]
    return d


@router.get("/correspondencias")
def listar(estado: str | None = None, s: Session = Depends(get_session), _u=Depends(SOLO_STEWARD)):
    """Códigos sin vincular con hasta 3 candidatas de AI-M03 cada uno (solo DATA_STEWARD)."""
    q = select(CodigoSinVincular).order_by(CodigoSinVincular.id)
    if estado:
        q = q.where(CodigoSinVincular.estado == estado.upper())
    universo = _candidatos_universo(s)
    items = [_item(c, universo) for c in s.scalars(q)]
    todos = list(s.scalars(select(CodigoSinVincular.estado)))
    return dict(modelo=dict(version=m03.MODEL_VERSION, umbral=m03.UMBRAL, tipo="método de similitud por reglas, no un modelo entrenado",
                            aviso="AI-M03 solo sugiere: la correspondencia (DO-07) existe únicamente si el Data Steward la aprueba."),
                conteo={e: todos.count(e) for e in ("PENDIENTE", "APROBADO", "RECHAZADO")}, total=len(items), items=items)


def _pendiente(s: Session, cid: int) -> CodigoSinVincular:
    c = s.get(CodigoSinVincular, cid)
    if not c:
        raise HTTPException(404, "Código no encontrado")
    if c.estado != "PENDIENTE":
        raise HTTPException(409, f"El código ya está {c.estado.lower()}: la decisión no se puede cambiar")
    return c


@router.post("/correspondencias/{cid}/aprobar")
def aprobar(cid: int, body: AprobarIn, s: Session = Depends(get_session), u=Depends(SOLO_STEWARD)):
    """Aprueba UNA de las candidatas que AI-M03 propone para ese código; solo así se crea la ReferenciaLocal (DO-07)."""
    c = _pendiente(s, cid)
    cand = {x["lot_id"]: x for x in m03.proponer(dict(codigo_local=c.codigo_local, fundo=c.fundo, variedad=c.variedad, fecha=c.fecha, kg=c.kg),
                                                  _candidatos_universo(s))}
    if body.lot_id not in cand:
        raise HTTPException(422, "Ese lote no es una candidata de AI-M03 para este código (o no hay candidato confiable)")
    ahora = ahora_utc()
    s.add(ReferenciaLocal(codigo_local=c.codigo_local, fuente=c.fuente or "N/D", lot_id=body.lot_id, aprobado_por=u["sub"], aprobado_en=ahora))
    c.estado, c.resuelto_por, c.resuelto_en = "APROBADO", u["sub"], ahora
    c.lot_id_aprobado, c.confianza, c.model_version = body.lot_id, cand[body.lot_id]["confianza"], m03.MODEL_VERSION
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "Ya existe una correspondencia aprobada para ese código y fuente")
    return _item(c, [])


@router.post("/correspondencias/{cid}/ninguno")
def ninguno(cid: int, s: Session = Depends(get_session), u=Depends(SOLO_STEWARD)):
    """«Ninguno»: el Data Steward descarta las candidatas. No se crea ninguna correspondencia; el código queda RECHAZADO."""
    c = _pendiente(s, cid)
    c.estado, c.resuelto_por, c.resuelto_en, c.model_version = "RECHAZADO", u["sub"], ahora_utc(), m03.MODEL_VERSION
    s.commit()
    return _item(c, [])
