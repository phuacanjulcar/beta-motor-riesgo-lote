"""Fase 8 · Brechas (GAP), indicadores SM-01/02/03/06 y KPI de merma y rechazo. Solo lectura."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api import brechas, indicadores, merma
from api.db import get_session
from api.seguridad import usuario_actual

router = APIRouter(tags=["brechas e indicadores"])


@router.get("/brechas")
def lista(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Los 19 GAP del Gap Register (IDs, nombres y decisiones del CSV), con pantalla, indicador calculado y estado en la app."""
    return brechas.evaluar(s)


@router.get("/indicadores")
def indicadores_sm(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    return indicadores.todos(s)


@router.get("/kpi/merma")
def kpi_merma(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """% merma = Σ merma_kg ÷ Σ kg cosechados · % rechazo = kg RECHAZADO ÷ kg cosechados · por etapa E1–E7, tipo M1–M4 y fundo (por genealogía)."""
    return merma.kpi(s)
