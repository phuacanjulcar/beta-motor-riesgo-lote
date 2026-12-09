"""Fase 3 · Calidad del dato: DQ-01..DQ-07 y GR-07 (B1, B2, B3 · GAP-D02, GAP-D03). Una prueba positiva y una negativa por regla."""
import csv
import io
import os
from datetime import datetime, timezone

import openpyxl
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api import dq
from api.ids import lot_id
from api.importador import HOJAS, importar
from api.models import Base
from api.tests.conftest import token

AQUI = os.path.dirname(__file__)
EJEMPLO = os.path.join(AQUI, "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
T0 = datetime(2026, 10, 14, 11, 0, tzinfo=timezone.utc)
A, B, C = (lot_id("Olmos", T0, n) for n in (1, 2, 3))  # COSECHA, PROCESO, PALLET


def _libro(**hojas) -> bytes:
    """Un libro con las hojas pedidas: fila 1 = descripción, fila 2 = encabezados, datos desde la fila 3."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nombre, (_, columnas, _) in HOJAS.items():
        ws = wb.create_sheet(nombre)
        ws.append([f"descripción {nombre}"])
        ws.append(columnas)
        for fila in hojas.get(nombre, []):
            ws.append([fila.get(c) for c in columnas])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def lote(i, tipo="COSECHA"):
    return dict(lot_id=i, tipo_lote=tipo, codigo_local=f"L-{i[-4:]}", fundo="FND-OLM-01", variedad="Biloxi",
                fecha_creacion="2026-10-14T11:00:00Z", kg=100)


def rel(p, h, tipo="SPLIT"):
    return dict(padre_lot_id=p, hijo_lot_id=h, tipo=tipo, kg_aportado=100)


def qa(n, l, estado, por="STK-04 Calidad", ver=1, hora="2026-10-14T17:00:00Z"):
    return dict(qa_id=f"QA-{n:04d}", lot_id=l, estado=estado, version=ver, decidido_en=hora, decidido_por=por)


def ev(n, l, etapa="E2", rol="STK-03", hora="2026-10-14T12:00:00Z", **k):
    return dict(event_id=f"EV-{n:04d}", lot_id=l, etapa=etapa, tipo_evento="X", ocurrido_en=hora, registrado_en=hora,
                rol_responsable=rol, fuente="SRC-01", **k)


def lectura(n, hora="2026-10-14T11:00:00Z", zona="CAMARA", valor=0.7, equipo="PT-1"):
    return dict(reading_id=f"R-{n:06d}", equipo_id=equipo, punto="CAM-01", tipo_equipo="Pt100", valor_c=valor, ocurrido_en=hora, zona=zona)


GENEALOGIA_OK = dict(Lotes=[lote(A), lote(B, "PROCESO"), lote(C, "PALLET")], Genealogia=[rel(A, B, "MERGE"), rel(B, C)])


@pytest.fixture()
def bd():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def evaluar(bd, **hojas):
    importar(bd, [("c.xlsx", _libro(**hojas))], "ds")
    return dq.evaluar(bd)


def regla(r, cod):
    return next(x for x in r["reglas"] if x["regla"] == cod)


def hallazgos(r, cod):
    return [h for h in r["hallazgos"] if h["regla"] == cod]


# ------------------------------------------------------------------ sin datos
def test_sin_importaciones_todas_las_reglas_son_sin_datos(bd):
    r = dq.evaluar(bd)
    assert [x["regla"] for x in r["reglas"]] == list(dq.REGLAS) and r["hallazgos"] == []
    assert {x["estado"] for x in r["reglas"]} == {"SIN_DATOS"}


# ------------------------------------------------------------------ DQ-01 lot_id único
def test_dq01_cumple_con_lot_id_unicos(bd):
    r = evaluar(bd, **GENEALOGIA_OK)
    assert regla(r, "DQ-01")["estado"] == "CUMPLE" and not hallazgos(r, "DQ-01")


def test_dq01_hallazgo_con_lot_id_repetido_o_mal_formado(bd):
    r = evaluar(bd, Lotes=[lote(A), lote(A), lote("MAL-ID")])
    hs = hallazgos(r, "DQ-01")
    assert regla(r, "DQ-01")["estado"] == "CON_HALLAZGOS" and hs and {h["hoja"] for h in hs} == {"Lotes"}
    assert all(h["fila"] in (4, 5) for h in hs)  # la fila del Excel (fila 1 descripción, 2 encabezados)


# ------------------------------------------------------------------ DQ-02 relaciones sin padre
def test_dq02_cumple_si_todo_proceso_y_pallet_tiene_padre(bd):
    r = evaluar(bd, **GENEALOGIA_OK)
    assert regla(r, "DQ-02")["estado"] == "CUMPLE"


def test_dq02_relacion_con_padre_inexistente(bd):
    fantasma = lot_id("Olmos", T0, 99)
    r = evaluar(bd, Lotes=[lote(A), lote(B, "PROCESO")], Genealogia=[rel(fantasma, B)])
    (h,) = hallazgos(r, "DQ-02")
    assert (h["hoja"], h["fila"]) == ("Genealogia", 3) and fantasma in h["referencia"] and h["estado"] == "NO CARGADA"


def test_dq02_lote_proceso_sin_padre(bd):
    r = evaluar(bd, Lotes=[lote(A), lote(B, "PROCESO")])
    (h,) = hallazgos(r, "DQ-02")
    assert h["referencia"] == B and h["hoja"] == "Lotes"


# ------------------------------------------------------------------ DQ-03 evento sin rol/zona/lote
def test_dq03_cumple_con_eventos_completos(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Eventos=[ev(1, A)])
    assert regla(r, "DQ-03")["estado"] == "CUMPLE"


def test_dq03_evento_sin_rol_y_con_hora_sin_zona(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Eventos=[ev(1, A, rol=None), ev(2, A, hora="2026-10-14 12:00")])
    hs = hallazgos(r, "DQ-03")
    assert [(h["hoja"], h["fila"], h["referencia"]) for h in hs] == [("Eventos", 3, "EV-0001"), ("Eventos", 4, "EV-0002")]
    assert all(h["estado"] == "NO CARGADA" for h in hs)


# ------------------------------------------------------------------ DQ-04 decisión sin autoridad
def test_dq04_cumple_si_decide_calidad(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, A, "LIBERADO")])
    assert regla(r, "DQ-04")["estado"] == "CUMPLE"


def test_dq04_decision_de_otro_rol_se_carga_con_marca(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, A, "LIBERADO", por="STK-05 Logística")])
    (h,) = hallazgos(r, "DQ-04")
    assert (h["hoja"], h["fila"], h["referencia"], h["estado"]) == ("Calidad", 3, "QA-0001", "CARGADA CON MARCA")


# ------------------------------------------------------------------ DQ-05 lecturas sin zona horaria
def test_dq05_cumple_con_lecturas_con_zona(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Lecturas=[lectura(1), lectura(2)])
    assert regla(r, "DQ-05")["estado"] == "CUMPLE"


def test_dq05_lecturas_sin_zona_horaria_se_agrupan_en_un_hallazgo(bd):
    r = evaluar(bd, Lotes=[lote(A)], Lecturas=[lectura(i, hora="2026-10-14 07:00") for i in range(1, 6)] + [lectura(6)])
    (h,) = hallazgos(r, "DQ-05")
    assert h["cantidad"] == 5 and (h["fila"], h["fila_hasta"]) == (3, 7) and h["hoja"] == "Lecturas"
    assert regla(r, "DQ-05")["afectados"] == 5 and regla(r, "DQ-05")["hallazgos"] == 1


# ------------------------------------------------------------------ DQ-06 event_id duplicado
def test_dq06_cumple_sin_duplicados(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Eventos=[ev(1, A), ev(2, A)])
    assert regla(r, "DQ-06")["estado"] == "CUMPLE"


def test_dq06_duplicado_queda_marcado_y_no_se_carga_dos_veces(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Eventos=[ev(1, A), ev(1, A)])
    (h,) = hallazgos(r, "DQ-06")
    assert (h["hoja"], h["fila"], h["referencia"], h["estado"]) == ("Eventos", 4, "EV-0001", "NO CARGADA")


# ------------------------------------------------------------------ DQ-07 descendiente de HOLD liberado sin Calidad
def test_dq07_cumple_si_el_descendiente_sigue_en_hold(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD")])
    assert regla(r, "DQ-07")["estado"] == "CUMPLE"


def test_dq07_cumple_si_calidad_decide_despues_sobre_el_hijo(bd):
    r = evaluar(bd, **GENEALOGIA_OK,
                Calidad=[qa(1, B, "HOLD", hora="2026-10-14T17:00:00Z"), qa(2, C, "LIBERADO", hora="2026-10-14T18:00:00Z")])
    assert regla(r, "DQ-07")["estado"] == "CUMPLE"


def test_dq07_liberado_por_otro_rol_no_libera_al_descendiente(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD"), qa(2, C, "LIBERADO", por="STK-05 Logística", hora="2026-10-14T18:00:00Z")])
    (h,) = hallazgos(r, "DQ-07")
    assert (h["hoja"], h["fila"], h["referencia"]) == ("Calidad", 4, "QA-0002")


# ------------------------------------------------------------------ GR-07 despacho de pallet retenido sin excepción
def test_gr07_cumple_sin_despacho_de_pallet_retenido(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD")], Eventos=[ev(1, C, etapa="E5")])
    assert regla(r, "GR-07")["estado"] == "CUMPLE"


def test_gr07_cumple_si_hay_excepcion_registrada(bd):
    exc = dict(excepcion_id="EXO-0001", tipo="DESPACHO_EN_HOLD", lot_id=C, ocurrido_en="2026-10-15T01:00:00Z", estado="ABIERTA")
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD")], Eventos=[ev(1, C, etapa="E7")], Excepciones=[exc])
    assert regla(r, "GR-07")["estado"] == "CUMPLE"


def test_gr07_despacho_de_pallet_en_hold_heredado_sin_excepcion(bd):
    r = evaluar(bd, **GENEALOGIA_OK, Calidad=[qa(1, B, "HOLD")], Eventos=[ev(1, C, etapa="E7")])
    (h,) = hallazgos(r, "GR-07")
    assert (h["hoja"], h["fila"], h["referencia"]) == ("Eventos", 3, "EV-0001")


# ------------------------------------------------------------------ el EJEMPLO: aceptación
def test_ejemplo_muestra_los_hallazgos_con_regla_hoja_y_fila(bd):
    importar(bd, [("e.xlsx", open(EJEMPLO, "rb").read())], "ds")
    r = dq.evaluar(bd)
    assert {x["regla"]: x["estado"] for x in r["reglas"]}["DQ-01"] == "CUMPLE"
    esperado = {"DQ-02": [("Genealogia", 17)], "DQ-03": [("Eventos", 11), ("Eventos", 51)], "DQ-04": [("Calidad", 9)],
                "DQ-05": [("Lecturas", 2346)], "DQ-06": [("Eventos", 58)], "DQ-07": [("Calidad", 9)], "GR-07": [("Eventos", 62)]}
    assert {c: [(h["hoja"], h["fila"]) for h in hallazgos(r, c)] for c in esperado} == esperado
    (g,) = hallazgos(r, "DQ-05")
    assert g["cantidad"] == 36 and g["fila_hasta"] == 2451
    assert r["total_hallazgos"] == 8


def test_alcance_por_importacion(bd):
    importar(bd, [("e.xlsx", open(EJEMPLO, "rb").read())], "ds")
    from sqlalchemy import select
    from api.models import Importacion
    iid = bd.scalar(select(Importacion.import_id))
    assert dq.evaluar(bd, iid)["total_hallazgos"] == dq.evaluar(bd)["total_hallazgos"] == 8


# ------------------------------------------------------------------ HTTP
def test_http_roles_csv_y_solo_lectura(client):
    for rol in ("datasteward", "calidad", "gerencia", "planta"):
        h = token(client, rol)
        assert client.get("/dq", headers=h).status_code == 200
    assert client.get("/dq").status_code in (401, 403)
    h = token(client, "datasteward")
    assert client.get("/dq?import_id=NO-EXISTE", headers=h).status_code == 404
    r = client.get("/dq/export.csv", headers=h)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    filas = list(csv.reader(io.StringIO(r.text.lstrip("﻿"))))
    assert filas[0] == ["regla", "objeto", "hoja", "fila", "fila_hasta", "cantidad", "referencia", "estado", "detalle"]
    assert client.post("/dq", headers=h).status_code == 405  # nada escribe
