"""Fase 7 · Cierre de alertas de frío por STK-03 / STK-04, precisión y etiquetas exportables (E4, F4). Nada de esto toca la Calidad (PR-06)."""
import csv
import io
import os

import openpyxl
import pytest

from api.tests.conftest import token

EJEMPLO = os.path.join(os.path.dirname(__file__), "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture(scope="module")
def c(client):
    client.post("/import", headers=token(client, "datasteward"), files=[("archivos", ("e.xlsx", open(EJEMPLO, "rb").read(), XLSX))])
    client.post("/frio/recalcular", headers=token(client, "calidad"))  # por si el ejemplo ya estaba importado de antes
    return client


def alerta(c, tipo):
    items = c.get("/frio/alertas", headers=token(c, "planta")).json()["items"]
    return next(a for a in items if a["tipo"] == tipo)


def cerrar(c, rol, alerta_id, **cuerpo):
    return c.post(f"/frio/alertas/{alerta_id}/cierre", headers=token(c, rol), json=cuerpo)


def test_gerencia_y_data_steward_no_pueden_cerrar_alertas(c):
    a = alerta(c, "UMBRAL_TEMPERATURA")
    assert a["estado"] == "ABIERTA" and a["cierre"] is None
    for rol in ("gerencia", "datasteward"):
        r = cerrar(c, rol, a["alerta_id"], resultado="CONFIRMADA", causa="COMPRESOR")
        assert r.status_code == 403
    assert c.post(f"/frio/alertas/{a['alerta_id']}/cierre", json=dict(resultado="CONFIRMADA", causa="SENSOR")).status_code in (401, 403)
    assert alerta(c, "UMBRAL_TEMPERATURA")["estado"] == "ABIERTA"  # ningún intento cambió nada


def test_validaciones_del_cierre(c):
    a = alerta(c, "PREFRIO_LENTO")["alerta_id"]
    assert cerrar(c, "planta", a, resultado="TAL_VEZ", causa="COMPRESOR").status_code == 422
    assert cerrar(c, "planta", a, resultado="CONFIRMADA", causa="BRUJERIA").status_code == 422
    assert cerrar(c, "planta", a, resultado="CONFIRMADA", causa="OTRO").status_code == 422  # OTRO exige comentario
    assert cerrar(c, "planta", "NO-EXISTE", resultado="CONFIRMADA", causa="SENSOR").status_code == 404
    assert alerta(c, "PREFRIO_LENTO")["estado"] == "ABIERTA"


def test_planta_cierra_como_stk03_y_la_etiqueta_queda_con_usuario_y_fecha(c):
    a = alerta(c, "UMBRAL_TEMPERATURA")
    r = cerrar(c, "planta", a["alerta_id"], resultado="confirmada", causa="compresor", comentario="  Compresor 2 con falla  ")
    assert r.status_code == 200
    cierre = r.json()["cierre"]
    assert (cierre["resultado"], cierre["causa"], cierre["comentario"]) == ("CONFIRMADA", "COMPRESOR", "Compresor 2 con falla")
    assert (cierre["cerrada_por"], cierre["rol"]) == ("planta", "STK-03") and cierre["cerrada_en"]
    guardada = alerta(c, "UMBRAL_TEMPERATURA")
    assert guardada["estado"] == "CONFIRMADA" and guardada["cierre"]["cerrada_por"] == "planta"
    assert cerrar(c, "calidad", a["alerta_id"], resultado="DESCARTADA", causa="SENSOR").status_code == 409  # un cierre no se cambia


def test_calidad_stk04_tambien_puede_cerrar(c):
    a = alerta(c, "ANOMALIA_SUGERIDA")
    r = cerrar(c, "calidad", a["alerta_id"], resultado="DESCARTADA", causa="SENSOR")
    assert r.status_code == 200 and r.json()["cierre"]["rol"] == "STK-04" and r.json()["cierre"]["comentario"] is None


def test_precision_es_confirmadas_sobre_confirmadas_mas_descartadas(c):
    p = c.get("/frio/precision", headers=token(c, "gerencia")).json()  # gerencia sí puede ver
    assert (p["confirmadas"], p["descartadas"], p["abiertas"], p["total"]) == (1, 1, 1, 3)
    assert p["precision"] == 0.5
    assert p["por_origen"]["REGLA"]["precision"] == 1.0 and p["por_origen"]["AI-M02"]["precision"] == 0.0
    assert p["por_causa"]["COMPRESOR"] == 1 and p["por_causa"]["SENSOR"] == 1 and "no se entrena" in p["nota"]


def test_exportar_etiquetas_a_csv_y_xlsx(c):
    h = token(c, "gerencia")
    r = c.get("/frio/export?formato=csv&solo=etiquetas", headers=h)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    filas = list(csv.DictReader(io.StringIO(r.text.lstrip("﻿"))))
    assert len(filas) == 2 and {f["resultado"] for f in filas} == {"CONFIRMADA", "DESCARTADA"}
    assert all(f["etiquetado_por"] and f["etiquetado_en_utc"] and f["rol"] in ("STK-03", "STK-04") and f["causa"] for f in filas)
    x = c.get("/frio/export?formato=xlsx&solo=alertas", headers=h)
    assert x.status_code == 200 and XLSX in x.headers["content-type"]
    hoja = openpyxl.load_workbook(io.BytesIO(x.content)).active
    cabecera = [celda.value for celda in hoja[1]]
    assert "causa" in cabecera and "etiquetado_por" in cabecera and hoja.max_row == 4  # cabecera + las 3 alertas (una sigue abierta)
    assert c.get("/frio/export?formato=pdf", headers=h).status_code == 422


def test_cerrar_alertas_no_cambia_el_estado_de_calidad_y_recalcular_conserva_el_cierre(c):
    h = token(c, "calidad")
    antes = c.get("/calidad/estados?size=100", headers=h).json()
    c.post("/frio/recalcular", headers=h)
    despues = c.get("/calidad/estados?size=100", headers=h).json()
    assert antes["conteo"] == despues["conteo"] and antes["items"] == despues["items"]
    assert alerta(c, "UMBRAL_TEMPERATURA")["estado"] == "CONFIRMADA"  # recalcular no reabre lo ya etiquetado
    assert alerta(c, "ANOMALIA_SUGERIDA")["cierre"]["causa"] == "SENSOR"
    rutas = [(m, r.path) for r in c.app.routes for m in getattr(r, "methods", set()) if m in {"POST", "PUT", "PATCH", "DELETE"}]
    assert sorted(p for _, p in rutas if p.startswith("/frio")) == ["/frio/alertas/{alerta_id}/cierre", "/frio/recalcular"]
