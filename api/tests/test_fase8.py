"""Fase 8 · Brechas (los 19 GAP del Gap Register), indicadores SM-01/02/03/06 y KPI de merma y rechazo (GAP-B05)."""
import csv
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api import brechas, merma
from api.importador import importar
from api.models import Base
from api.tests.conftest import token
from api.tests.test_fase3 import A, B, C, _libro, ev, lote, qa

AQUI = os.path.dirname(__file__)
EJEMPLO = os.path.join(AQUI, "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
REGISTRO = os.path.join(AQUI, "..", "..", "docs", "gap_register.csv")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
IDS = ["GAP-B01", "GAP-B02", "GAP-B03", "GAP-B04", "GAP-B05", "GAP-D01", "GAP-D02", "GAP-D03", "GAP-A01", "GAP-A02", "GAP-A03",
       "GAP-T01", "GAP-T02", "GAP-T03", "GAP-T04", "GAP-T05", "GAP-T06", "GAP-T07", "GAP-T08"]
FUERA = {"GAP-A03", "GAP-T02", "GAP-T03", "GAP-T05", "GAP-T07", "GAP-B03"}


def register():
    """El CSV del repositorio leído por separado (así la prueba no depende del código que lo carga)."""
    with open(REGISTRO, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.reader(f))
    return [dict(zip(filas[1], r)) for r in filas[2:] if r and r[0].strip()]


@pytest.fixture()
def bd():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


@pytest.fixture(scope="module")
def ejemplo():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        importar(s, [("e.xlsx", open(EJEMPLO, "rb").read())], "ds")
        yield s


def por_id(r):
    return {g["id"]: g for g in r["items"]}


# ------------------------------------------------------------------ los 19 GAP son los del Gap Register
def test_el_register_del_repositorio_tiene_los_19_gap(bd):
    assert [g["ID"] for g in register()] == IDS and len(IDS) == 19


def test_la_app_usa_los_mismos_ids_nombres_y_decisiones_del_register(bd):
    r = brechas.evaluar(bd)
    assert [g["id"] for g in r["items"]] == IDS == [g["ID"] for g in register()]  # mismo orden, ningún ID inventado ni cambiado
    for app, reg in zip(r["items"], register()):
        assert (app["nombre"], app["prioridad"], app["decision"], app["candidato_crc"], app["fase"], app["registro"], app["unidad_que_se_compara"]) == (
            reg["Nombre"], reg["Prioridad"], reg["Decisión"], reg["Candidato → CRC"], reg["Fase"], reg["Registro con detalle"], reg["Unidad que se compara"])
    assert por_id(r)["GAP-T08"]["decision"] == "Defer" and por_id(r)["GAP-D01"]["decision"] == "Resolve"


def test_los_estados_de_la_app_son_una_columna_aparte(bd):
    r = brechas.evaluar(bd)
    assert {g["id"] for g in r["items"] if g["estado_app"] == "fuera del alcance"} == FUERA
    assert {g["estado_app"] for g in r["items"]} <= set(brechas.ESTADOS)
    assert all(g["indicador"] is None and g["motivo"] for g in r["items"] if g["id"] in FUERA)
    assert all(g["indicador"] and g["pantallas"] for g in r["items"] if g["id"] not in FUERA)
    assert sum(r["conteo"].values()) == 19


def test_sin_importaciones_los_gap_de_planilla_quedan_sin_datos_y_no_atendidos(bd):
    g = por_id(brechas.evaluar(bd))
    assert g["GAP-A01"]["estado_app"] == "sin datos" and g["GAP-T01"]["estado_app"] == "sin datos" and g["GAP-T08"]["estado_app"] == "con hallazgos"
    assert g["GAP-B03"]["estado_app"] == "fuera del alcance"


# ------------------------------------------------------------------ con el EJEMPLO
def test_ejemplo_estados_e_indicadores_calculados_con_los_datos_cargados(ejemplo):
    g = por_id(brechas.evaluar(ejemplo))
    est = {k: v["estado_app"] for k, v in g.items()}
    assert est["GAP-B01"] == est["GAP-B05"] == est["GAP-A02"] == est["GAP-T06"] == est["GAP-T08"] == "atendida" or est["GAP-T06"] == "con hallazgos"
    assert est["GAP-B02"] == est["GAP-D01"] == est["GAP-D02"] == est["GAP-D03"] == est["GAP-A01"] == est["GAP-T01"] == est["GAP-T04"] == est["GAP-B04"] == "con hallazgos"
    assert g["GAP-B02"]["indicador"]["valor"] == 83.3 and g["GAP-D01"]["indicador"]["valor"] == 8.3  # SM-02 y SM-03
    assert g["GAP-B04"]["indicador"]["valor"] == 1 and g["GAP-D02"]["indicador"]["valor"] == 3  # GR-07 y DQ-03 ×2 + DQ-06
    assert g["GAP-T01"]["indicador"]["valor"] == 99.33 and g["GAP-A01"]["indicador"]["valor"] == 99.93
    assert g["GAP-B05"]["indicador"]["valor"] == 100.0  # SM-06
    assert g["GAP-A02"]["indicador"]["cumple"] is True and g["GAP-A02"]["indicador"]["valor"] < 35 * 60_000  # SM-01


def test_sm02_y_sm03_senalan_el_pallet_huerfano(ejemplo):
    from api import indicadores
    sm02, sm03 = indicadores.sm02(ejemplo, True), indicadores.sm03(ejemplo, True)
    assert (sm02["pallets"], sm02["completos"]) == (6, 5) and sm02["incompletos"][0]["lot_id"] == "OLM02-01M4Y0JEE0BH8VGS9ZM5H3BV4H"
    assert sm03["huerfanos"] == 1 and sm03["lista"] == ["OLM02-01M4Y0JEE0BH8VGS9ZM5H3BV4H"] and sm03["relaciones_huerfanas"] == 1


# ------------------------------------------------------------------ KPI de merma y rechazo
def test_kpi_merma_formula_unica_con_el_ejemplo(ejemplo):
    k = merma.kpi(ejemplo)
    assert k["kg_cosechados"] == 3309 and k["merma_kg"] == 494 and k["pct_merma"] == round(100 * 494 / 3309, 2)
    assert k["rechazo_kg"] == 359 and k["pct_rechazo"] == round(100 * 359 / 3309, 2) and k["lotes_rechazados"] == ["ICA01-01M4XSDJ7019X9YP981068VCD1"]
    assert round(sum(x["merma_kg"] for x in k["por_etapa"]), 2) == k["merma_kg"]  # por etapa E1–E7
    assert round(sum(x["merma_kg"] for x in k["por_tipo"]) + k["merma_sin_tipo_kg"], 2) == k["merma_kg"]  # por tipo M1–M4
    assert round(sum(x["merma_kg"] for x in k["por_fundo"]), 2) == k["merma_kg"]  # la atribución por genealogía conserva el total
    assert round(sum(x["kg_cosechados"] for x in k["por_fundo"]), 2) == k["kg_cosechados"]
    assert "estimado [DE]" in k["estimado"]["rotulo"] and "0,3" in k["estimado"]["detalle"]


def kg_rel(p, h, tipo, kg):
    return dict(padre_lot_id=p, hijo_lot_id=h, tipo=tipo, kg_aportado=kg)


def test_atribucion_a_fundo_segun_el_kg_aportado(bd):
    a, b = dict(lote(A), fundo="FND-A", kg=100), dict(lote(B), fundo="FND-B", kg=300)
    proceso = dict(lote(C, "PROCESO"), fundo="FND-A;FND-B", kg=400)
    importar(bd, [("c.xlsx", _libro(Lotes=[a, b, proceso], Genealogia=[kg_rel(A, C, "MERGE", 100), kg_rel(B, C, "MERGE", 300)],
                                    Eventos=[dict(ev(1, C, etapa="E3"), merma_kg=40, tipo_merma="M2")]))], "ds")
    k = merma.kpi(bd)
    por = {x["fundo"]: x for x in k["por_fundo"]}
    assert (por["FND-A"]["merma_kg"], por["FND-B"]["merma_kg"]) == (10.0, 30.0)  # 40 kg repartidos 100:300
    assert k["pct_merma"] == 10.0 and por["FND-A"]["pct_merma"] == 10.0 and por["FND-B"]["pct_merma"] == 10.0


def test_merma_de_un_lote_sin_padre_queda_sin_origen_y_el_rechazo_no_se_cuenta_dos_veces(bd):
    huerfano = dict(lote(B, "PROCESO"), kg=50)
    importar(bd, [("c.xlsx", _libro(Lotes=[dict(lote(A), kg=1000), huerfano, dict(lote(C, "PALLET"), kg=50)],
                                    Genealogia=[kg_rel(B, C, "SPLIT", 50)],
                                    Eventos=[dict(ev(1, B, etapa="E3"), merma_kg=5, tipo_merma="M1")],
                                    Calidad=[qa(1, B, "RECHAZADO"), qa(2, C, "RECHAZADO", hora="2026-10-14T18:00:00Z")]))], "ds")
    k = merma.kpi(bd)
    assert {x["fundo"]: x["merma_kg"] for x in k["por_fundo"]}[merma.SIN_ORIGEN] == 5.0
    assert k["rechazo_kg"] == 50 and k["lotes_rechazados"] == [B]  # el pallet hijo ya está dentro del lote rechazado


# ------------------------------------------------------------------ HTTP
@pytest.fixture(scope="module")
def c(client):
    client.post("/import", headers=token(client, "datasteward"), files=[("archivos", ("e.xlsx", open(EJEMPLO, "rb").read(), XLSX))])
    return client


def test_http_brechas_kpi_e_indicadores_para_todos_los_roles(c):
    for rol in ("gerencia", "calidad", "planta", "datasteward"):
        h = token(c, rol)
        r = c.get("/brechas", headers=h).json()
        assert r["total"] == 19 and [g["id"] for g in r["items"]] == IDS
        assert c.get("/kpi/merma", headers=h).status_code == 200 and c.get("/indicadores", headers=h).status_code == 200
    assert c.get("/brechas").status_code in (401, 403)
    assert c.get("/salud").json()["fase"] >= 8


def test_brechas_y_kpi_son_de_solo_lectura(c):
    rutas = [(m, r.path) for r in c.app.routes for m in getattr(r, "methods", set()) if m in {"POST", "PUT", "PATCH", "DELETE"}]
    assert not [x for x in rutas if x[1].startswith(("/brechas", "/kpi", "/indicadores"))]
