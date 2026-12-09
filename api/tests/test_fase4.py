"""Fase 4 · Estado de Calidad efectivo, solo lectura, con HOLD heredado (PR-06 · GR-04..GR-06 · DO-04)."""
import os

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

import pytest

from api import estado
from api.importador import importar
from api.models import Base, ResultadoCalidad
from api.tests.test_fase3 import A, B, C, GENEALOGIA_OK, _libro, qa

AQUI = os.path.dirname(__file__)
EJEMPLO = os.path.join(AQUI, "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
PALLET_GR07 = "OLM01-01M4Y004G0Q9G8XE6SZAEAVSNT"  # PAL-OLM-1014-004: el pallet de EV-1015-0059 (GR-07)
PROCESO_HOLD = "OLM01-01M4XPJ0H0HYGCPWPQ5E6EYCND"  # SEL-OLM-1014-R04: QA-0004 HOLD (STK-04)


@pytest.fixture()
def bd():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def estado_de(bd, lot, **hojas):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, **hojas))], "ds")
    return estado.estados(bd, [lot])[lot]


def test_sin_decision_es_pendiente(bd):
    e = estado_de(bd, A)
    assert e["estado"] == "PENDIENTE" and not e["heredado"] and e["qa_id"] is None


def test_decision_de_stk04_es_el_estado_propio(bd):
    e = estado_de(bd, A, Calidad=[qa(1, A, "LIBERADO")])
    assert (e["estado"], e["heredado"], e["qa_id"]) == ("LIBERADO", False, "QA-0001")


def test_hold_se_hereda_a_los_descendientes(bd):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD")]))], "ds")
    e = estado.estados(bd, [B, C])
    assert (e[B]["estado"], e[B]["heredado"]) == ("HOLD", False)
    assert (e[C]["estado"], e[C]["heredado"], e[C]["hereda_de"]["lot_id"]) == ("HOLD", True, B)
    assert estado.estados(bd, [A])[A]["estado"] == "PENDIENTE"  # hacia arriba (padres) no se hereda


def test_liberado_de_otro_rol_no_libera(bd):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD"), qa(2, C, "LIBERADO", por="STK-05 Logística",
                                                                              hora="2026-10-14T18:00:00Z")]))], "ds")
    e = estado.estados(bd, [C])[C]
    assert e["estado"] == "HOLD" and e["heredado"] and e["decisiones_sin_autoridad"][0]["qa_id"] == "QA-0002"


def test_decision_propia_posterior_de_stk04_libera(bd):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD"), qa(2, C, "LIBERADO", hora="2026-10-14T18:00:00Z")]))], "ds")
    e = estado.estados(bd, [C])[C]
    assert (e["estado"], e["heredado"]) == ("LIBERADO", False)


def test_liberacion_anterior_al_hold_no_protege(bd):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, Calidad=[qa(1, C, "LIBERADO", hora="2026-10-14T16:00:00Z"),
                                                              qa(2, B, "HOLD", hora="2026-10-14T17:00:00Z")]))], "ds")
    assert estado.estados(bd, [C])[C]["estado"] == "HOLD"


def test_rechazado_propio_no_se_pisa_con_hold_heredado(bd):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, Calidad=[qa(1, C, "RECHAZADO", hora="2026-10-14T16:00:00Z"),
                                                              qa(2, B, "HOLD", hora="2026-10-14T17:00:00Z")]))], "ds")
    e = estado.estados(bd, [C])[C]
    assert (e["estado"], e["heredado"]) == ("RECHAZADO", False)


def test_el_ejemplo_gr07_se_ve_en_hold_heredado(bd):
    importar(bd, [("e.xlsx", open(EJEMPLO, "rb").read())], "ds")
    e = estado.estados(bd, [PALLET_GR07, PROCESO_HOLD])
    p = e[PALLET_GR07]
    assert (p["estado"], p["heredado"]) == ("HOLD", True) and p["hereda_de"]["lot_id"] == PROCESO_HOLD
    assert p["hereda_de"]["codigo_local"] == "SEL-OLM-1014-R04" and p["decisiones_sin_autoridad"][0]["qa_id"] == "QA-0007"
    assert (e[PROCESO_HOLD]["estado"], e[PROCESO_HOLD]["heredado"]) == ("HOLD", False)


def test_el_estado_no_depende_del_modelo_ni_se_escribe(bd):
    importar(bd, [("c.xlsx", _libro(**GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD")]))], "ds")
    antes = [(r.qa_id, r.estado) for r in bd.scalars(select(ResultadoCalidad).order_by(ResultadoCalidad.qa_id))]
    estado.estados(bd, [A, B, C])
    assert [(r.qa_id, r.estado) for r in bd.scalars(select(ResultadoCalidad).order_by(ResultadoCalidad.qa_id))] == antes


# ------------------------------------------------------------------ HTTP (la base de la sesión: sintéticos + el EJEMPLO importado)
@pytest.fixture(scope="module")
def con_ejemplo(client):
    from api.tests.conftest import token
    r = client.post("/import", headers=token(client, "datasteward"),
                    files=[("archivos", ("Beta_Captura_Diaria_EJEMPLO.xlsx", open(EJEMPLO, "rb").read(),
                                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    assert r.status_code == 200
    return client


def test_http_gr07_se_ve_en_hold_heredado_en_el_detalle(con_ejemplo):
    from api.tests.conftest import token
    d = con_ejemplo.get(f"/lotes/{PALLET_GR07}", headers=token(con_ejemplo, "calidad")).json()
    c = d["calidad"]
    assert (c["estado"], c["heredado"]) == ("HOLD", True) and c["hereda_de"]["codigo_local"] == "SEL-OLM-1014-R04"
    assert "heredado" in c["explicacion"] and d["calidad_genealogia"][PROCESO_HOLD]["estado"] == "HOLD"
    assert d["prediccion"] is None  # el lote importado no tiene riesgo estimado: no se inventa un semáforo
    h = con_ejemplo.get(f"/lotes/{PALLET_GR07}/calidad", headers=token(con_ejemplo, "gerencia")).json()
    assert h["estado_efectivo"]["estado"] == "HOLD" and h["resultados"][0]["qa_id"] == "QA-0007"


def test_http_listado_de_estados_con_hold_heredado(con_ejemplo):
    from api.tests.conftest import token
    h = token(con_ejemplo, "planta")
    r = con_ejemplo.get("/calidad/estados?heredado=true&size=100", headers=h).json()
    assert PALLET_GR07 in {x["lot_id"] for x in r["items"]} and all(x["estado"] == "HOLD" and x["heredado"] for x in r["items"])
    todos = con_ejemplo.get("/calidad/estados?size=100", headers=h).json()
    assert todos["conteo"]["HOLD"] >= 1 and todos["conteo"]["HOLD_HEREDADO"] >= 1
    assert con_ejemplo.get("/calidad/estados").status_code in (401, 403)


def test_http_los_casos_demo_siguen_igual_y_sin_estado_de_calidad(con_ejemplo):
    from api.tests.conftest import token
    h = token(con_ejemplo, "calidad")
    esperado = {"DEMO-OK": "VERDE", "DEMO-ESPERA": "ROJO", "DEMO-FRIO": "ROJO"}
    for alias, semaforo in esperado.items():
        d = con_ejemplo.get(f"/lotes/{alias}", headers=h).json()
        assert d["prediccion"]["semaforo"] == semaforo
        assert d["calidad"]["estado"] == "PENDIENTE" and not d["calidad"]["heredado"]  # el semáforo NO es el estado de Calidad
    assert con_ejemplo.get("/lotes/DEMO-SENSOR", headers=h).json()["prediccion"]["dato_confiable"] is False


def test_ninguna_ruta_escribe_el_estado_de_calidad(client):
    escritura = [(m, r.path) for r in client.app.routes for m in getattr(r, "methods", set()) if m in {"POST", "PUT", "PATCH", "DELETE"}]
    assert not [x for x in escritura if "/calidad" in x[1]]
    assert not [x for x in escritura if x[1].startswith("/lotes")]
