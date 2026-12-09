"""Fase 5 · Trazabilidad completa (C1–C7 · GR-03 · DQ-02 · SM-01)."""
import os

import pytest

from api.tests.conftest import token

EJEMPLO = os.path.join(os.path.dirname(__file__), "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
PAL4 = "OLM01-01M4Y004G0Q9G8XE6SZAEAVSNT"  # PAL-OLM-1014-004 (GR-07)
PAL6 = "OLM02-01M4Y0JEE0BH8VGS9ZM5H3BV4H"  # PAL-OLM-1014-006: la relación venía con un padre inexistente (DQ-02)
CONT = "MSKU7781230"


@pytest.fixture(scope="module")
def c(client):
    r = client.post("/import", headers=token(client, "datasteward"),
                    files=[("archivos", ("Beta_Captura_Diaria_EJEMPLO.xlsx", open(EJEMPLO, "rb").read(),
                                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    assert r.status_code == 200
    return client


def H(c, rol="planta"):
    return token(c, rol)


# ------------------------------------------------------------------ búsqueda (lista de Lotes)
def test_el_pallet_de_gr07_se_encuentra_por_su_codigo_local_con_riesgo_sin_estimar(c):
    d = c.get("/lotes?q=PAL-OLM-1014-004", headers=H(c)).json()
    assert d["total"] == 1
    p = d["items"][0]
    assert p["lot_id"] == PAL4 and p["codigo_local"] == "PAL-OLM-1014-004"
    assert p["semaforo"] is None and p["prob_rechazo"] is None and p["riesgo"] == "SIN_ESTIMAR"
    assert (p["estado_calidad"]["estado"], p["estado_calidad"]["heredado"]) == ("HOLD", True)  # y sigue en HOLD heredado


def test_la_lista_incluye_pallets_importados_y_filtra_sin_estimar(c):
    d = c.get("/lotes?semaforo=SIN_ESTIMAR&size=100", headers=H(c)).json()
    assert PAL4 in {x["lot_id"] for x in d["items"]} and all(x["riesgo"] == "SIN_ESTIMAR" for x in d["items"])
    assert all(x["tipo"] == "PALLET" for x in d["items"])
    total = c.get("/lotes?size=100", headers=H(c)).json()["total"]
    primera = c.get("/lotes?size=100", headers=H(c)).json()["items"]
    ultima = c.get(f"/lotes?size=100&page={(total + 99) // 100}", headers=H(c)).json()["items"]
    assert primera[0]["riesgo"] == "ESTIMADO" and ultima[-1]["riesgo"] == "SIN_ESTIMAR"  # los sin estimar van al final


def test_busqueda_en_lotes_de_cualquier_tipo_por_contenedor_y_caja(c):
    por_codigo = c.get("/lotes?q=SEL-OLM-1014-R04&tipo=TODOS", headers=H(c)).json()["items"]
    assert [x["tipo"] for x in por_codigo] == ["PROCESO"]
    por_cosecha = c.get("/lotes?q=OLM01-1014-J01&tipo=TODOS", headers=H(c)).json()["items"]
    assert [x["tipo"] for x in por_cosecha] == ["COSECHA"]
    por_cont = c.get(f"/lotes?q={CONT}&tipo=TODOS&size=100", headers=H(c)).json()["items"]
    assert {"PAL-OLM-1014-001", "PAL-OLM-1014-004"} <= {x["codigo_local"] for x in por_cont}
    caja = c.get("/lotes/DEMO-ESPERA", headers=H(c)).json()["genealogia"]["cajas"][0]["caja_id"]
    assert c.get(f"/lotes?q={caja}", headers=H(c)).json()["items"][0]["alias_id"] == "DEMO-ESPERA"


# ------------------------------------------------------------------ detalle: linaje, kg, línea de tiempo, etapas
def test_ancestros_y_descendientes_con_kg_aportado(c):
    t = c.get(f"/lotes/{PAL4}", headers=H(c)).json()["trazabilidad"]
    anc = {x["codigo_local"]: x for x in t["ancestros"]}
    assert {"SEL-OLM-1014-R04"} <= set(anc) and anc["SEL-OLM-1014-R04"]["relacion"] == "SPLIT" and anc["SEL-OLM-1014-R04"]["nivel"] == 1
    cosechas = {x["codigo_local"]: x for x in t["cosechas_origen"]}
    assert cosechas and all(x["tipo"] == "COSECHA" and x["kg_aportado"] is not None for x in cosechas.values())  # kg aportado (GR-02)
    assert t["descendientes"] == []
    proceso = c.get("/lotes/OLM01-01M4XPJ0H0HYGCPWPQ5E6EYCND", headers=H(c)).json()["trazabilidad"]
    assert PAL4 in {x["lot_id"] for x in proceso["descendientes"]}


def test_linea_de_tiempo_con_rol_y_fuente_y_etapas_cubiertas(c):
    t = c.get(f"/lotes/{PAL4}", headers=H(c)).json()["trazabilidad"]
    ev = t["linea_tiempo"]
    assert [e["ocurrido_en"] for e in ev] == sorted(e["ocurrido_en"] for e in ev)
    assert all(e["rol"] and e["fuente"] for e in ev)
    assert {e["etapa"] for e in ev} == set(t["etapas"]["cubiertas"])
    assert t["etapas"]["cubiertas"] + t["etapas"]["faltantes"] != [] and set(t["etapas"]["cubiertas"]) | set(t["etapas"]["faltantes"]) == {f"E{i}" for i in range(1, 8)}
    assert t["contenedores"][0]["contenedor_id"] == CONT and t["contenedores"][0]["destino"]


def test_sm01_muestra_el_tiempo_real_de_la_consulta(c):
    s = c.get(f"/lotes/{PAL4}", headers=H(c)).json()["trazabilidad"]["sm01"]
    assert s["objetivo_min"] == 35 and 0 < s["ms"] < 35 * 60_000 and s["cumple"] is True


# ------------------------------------------------------------------ cadena de frío
def test_cadena_de_frio_tunel_camara_contenedor_del_pallet(c):
    (cf,) = c.get(f"/lotes/{PAL4}", headers=H(c)).json()["trazabilidad"]["cadena_frio"]
    assert [t["zona"] for t in cf["tramos"]] == ["TUNEL", "CAMARA", "CONTENEDOR"]
    assert [t["punto"] for t in cf["tramos"]] == ["TUN-OLM-01", "CAM-OLM-02", CONT]
    con_datos = [t for t in cf["tramos"] if t["validas"]]
    assert con_datos and all(t["minimo"] <= t["maximo"] for t in con_datos)
    assert all(isinstance(t["minutos_sobre_umbral"], float) and t["umbral_c"] == 2.0 for t in con_datos)


def test_cadena_de_frio_de_un_lote_sintetico_usa_sus_lecturas(c):
    (cf,) = c.get("/lotes/DEMO-ESPERA", headers=H(c)).json()["trazabilidad"]["cadena_frio"]
    assert cf["tiene_lecturas"] and {t["zona"] for t in cf["tramos"]} <= {"TUNEL", "CAMARA", "CONTENEDOR"}


# ------------------------------------------------------------------ contenedor ↔ cosecha, y huérfanos
def test_de_un_contenedor_a_sus_lotes_de_cosecha_y_viceversa(c):
    d = c.get(f"/contenedores/{CONT}", headers=H(c)).json()
    assert d["contenedor"]["destino"] and d["sm01"]["cumple"]
    pallets = {p["codigo_local"] for p in d["pallets"]}
    assert {"PAL-OLM-1014-001", "PAL-OLM-1014-004"} <= pallets
    cosechas = {x["lot_id"] for x in d["cosechas_origen"]}
    assert cosechas and all(x["tipo"] == "COSECHA" for x in d["cosechas_origen"])
    for lot in list(cosechas)[:3]:  # viceversa: cada cosecha de origen llega a este contenedor
        t = c.get(f"/lotes/{lot}", headers=H(c)).json()["trazabilidad"]
        assert CONT in {k["contenedor_id"] for k in t["contenedores"]}
    assert c.get("/contenedores/NO-EXISTE", headers=H(c)).status_code == 404


def test_un_huerfano_se_marca(c):
    huerfano = c.get(f"/lotes/{PAL6}", headers=H(c)).json()["trazabilidad"]["huerfano"]
    assert huerfano["es"] and huerfano["regla"] == "DQ-02" and "padre" in huerfano["motivo"]
    assert c.get(f"/lotes/{PAL4}", headers=H(c)).json()["trazabilidad"]["huerfano"]["es"] is False
    assert c.get("/lotes/OLM01-01M4X13BW0M9S346Q3D25VT4F5", headers=H(c)).json()["trazabilidad"]["huerfano"]["es"] is False  # una cosecha no tiene padre


def test_detalle_de_pallet_importado_explica_el_riesgo_sin_estimar(c):
    d = c.get(f"/lotes/{PAL4}", headers=H(c)).json()
    assert d["prediccion"] is None and "sin estimar" in d["mensaje"].lower()
