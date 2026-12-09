"""Fase 1 · Identidad, tiempo y objetos faltantes (A2–A5, DO-01..DO-07, GAP-B01, GAP-D01, GAP-T04)."""
import re

from sqlalchemy import func, select

from api.ids import es_lot_id
from api.models import (Alerta, Caja, Contenedor, DecisionCalidad, EventoLote, GenealogiaLote, LecturaTemperatura, Lote,
                        ModeloVersion, Prediccion, ReferenciaLocal, ResultadoCalidad)
from api.tests.conftest import token

PREFIJOS = {"OLM01", "PAC01", "JAY01", "ICA01"}
HORA_CON_ZONA = [(Contenedor, "fecha_hora"), (Lote, "fecha_creacion"), (EventoLote, "ocurrido_en"), (EventoLote, "registrado_en"),
                 (LecturaTemperatura, "ocurrido_en"), (ResultadoCalidad, "decidido_en"), (ReferenciaLocal, "aprobado_en"),
                 (Alerta, "fecha_hora"), (DecisionCalidad, "fecha"), (Prediccion, "fecha_calculo"), (ModeloVersion, "fecha")]


def _sesion():
    from api.db import SessionLocal
    return SessionLocal()


def test_lot_id_ulid_unico_con_prefijo_de_fundo(client):
    with _sesion() as s:
        ids = list(s.scalars(select(Lote.lot_id).where(Lote.import_id.is_(None))))  # lo importado trae sus propios ids
    assert len(ids) == len(set(ids)) > 1000  # DQ-01
    assert all(len(i) >= 26 and es_lot_id(i) for i in ids)
    assert {i.split("-")[0] for i in ids} == PREFIJOS
    assert not any(re.match(r"^(PAL|PRO|COS|DEMO)", i) for i in ids)  # el id anterior ya no es el lot_id


def test_alias_y_codigo_local_son_distintos_del_lot_id(client):
    with _sesion() as s:
        l = s.scalar(select(Lote).where(Lote.alias_id == "DEMO-OK"))
        assert l and es_lot_id(l.lot_id) and l.tipo == "PALLET"
        cosecha = s.scalar(select(Lote).where(Lote.tipo == "COSECHA", Lote.codigo_local.is_not(None)))
        assert cosecha.codigo_local not in (cosecha.lot_id, cosecha.alias_id)
        sin_alias = s.scalar(select(func.count()).select_from(Lote).where(Lote.alias_id.is_(None), Lote.import_id.is_(None)))
    assert sin_alias == 0


def test_enlaces_antiguos_por_alias_siguen_funcionando(client):
    h = token(client, "planta")
    por_alias = client.get("/lotes/DEMO-OK", headers=h).json()
    por_id = client.get(f"/lotes/{por_alias['lote']['lot_id']}", headers=h).json()
    assert por_alias["lote"] == por_id["lote"]
    # la búsqueda encuentra por lot_id, alias o código local
    assert client.get("/lotes?q=DEMO-OK", headers=h).json()["total"] == 1
    assert client.get(f"/lotes?q={por_alias['lote']['lot_id'][:12]}", headers=h).json()["total"] > 1


def test_todas_las_horas_tienen_zona(client):
    with _sesion() as s:
        for modelo, col in HORA_CON_ZONA:
            filas = s.scalars(select(getattr(modelo, col)).where(getattr(modelo, col).is_not(None)).limit(500)).all()
            assert filas, f"{modelo.__name__}.{col} sin datos"
            assert all(f.tzinfo is not None and f.utcoffset().total_seconds() == 0 for f in filas), f"{modelo.__name__}.{col}"


def test_no_se_guardan_horas_sin_zona(client):
    import datetime as dt

    import pytest
    with _sesion() as s:
        s.add(Contenedor(contenedor_id="X-SIN-ZONA", destino="x", fecha_hora=dt.datetime(2025, 1, 1)))
        with pytest.raises(Exception, match="sin zona"):
            s.flush()
        s.rollback()


def test_eventos_con_rol_fuente_y_registro_posterior(client):
    with _sesion() as s:
        evs = s.scalars(select(EventoLote).limit(3000)).all()
    assert all(e.rol_responsable and e.fuente and e.tipo_evento for e in evs)  # DQ-03
    assert all(e.registrado_en >= e.ocurrido_en for e in evs)  # ocurrido_en ≠ registrado_en
    assert {e.etapa for e in evs} == {"E1", "E2", "E3", "E4", "E5", "E6", "E7"}
    e7 = [e for e in evs if e.etapa == "E7"]
    assert e7 and all(e.contenedor_id for e in e7)


def test_genealogia_con_kg_aportado_y_evento(client):
    with _sesion() as s:
        gen = s.scalars(select(GenealogiaLote)).all()
        assert gen and all(g.kg_aportado is not None and g.event_id for g in gen)
        merge = [g for g in gen if g.tipo == "MERGE"]
        proceso = s.get(Lote, merge[0].hijo)
        aportes = [g.kg_aportado for g in merge if g.hijo == proceso.lot_id]
        assert len(aportes) == 2 and abs(sum(aportes) - proceso.kg) < 1e-6  # GR-02: el proceso suma lo que aporta cada padre
        assert s.scalar(select(func.count()).select_from(Caja)) > 0


def test_do04_resultado_calidad_existe_y_es_solo_lectura(client):
    h = token(client, "calidad")
    lista = client.get("/calidad?size=100", headers=h).json()
    assert lista["total"] > 0 and {r["estado"] for r in lista["items"]} <= {"PENDIENTE", "HOLD", "LIBERADO", "RECHAZADO"}
    assert all(r["decidido_rol"] == "STK-04" and r["decidido_por"] for r in lista["items"])  # DQ-04
    pallet = client.get("/lotes/DEMO-OK", headers=h).json()["lote"]["lot_id"]
    assert client.get(f"/lotes/{pallet}/calidad", headers=h).json()["resultados"] == []  # SIN RESULTADO: nadie decidió aún
    assert client.get("/lotes/NO-EXISTE/calidad", headers=h).status_code == 404


def test_ninguna_ruta_escribe_en_do04_ni_do07(client):
    """PR-06 / GR-04: la app no cambia el estado de Calidad; DO-07 solo se crea con aprobación (Fase 9)."""
    escrituras = {"POST", "PUT", "PATCH", "DELETE"}
    protegidas = [r for r in client.app.routes if hasattr(r, "methods") and
                  any(p in r.path for p in ("/calidad", "/referencias-locales"))]
    assert {r.path for r in protegidas} >= {"/calidad", "/lotes/{lot_id}/calidad", "/referencias-locales"}
    assert not [r.path for r in protegidas if r.methods & escrituras]
    assert not [r.path for r in client.app.routes if hasattr(r, "methods") and r.methods & escrituras
                and any(p in r.path for p in ("liberar", "hold", "retener", "estado"))]


def test_do07_referencias_aprobadas_por_data_steward(client):
    r = client.get("/referencias-locales?size=100", headers=token(client, "gerencia")).json()
    assert r["total"] > 0 and all(x["aprobado_por"] and x["aprobado_en"] for x in r["items"])
