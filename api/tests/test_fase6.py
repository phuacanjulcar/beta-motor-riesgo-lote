"""Fase 6 · Cadena de frío: AI-M01 completo, AI-M02, regla de umbral (solo cámara y contenedor) y que nada toque el estado de Calidad."""
import os
from datetime import timedelta

import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from api import frio
from api.importador import importar
from api.models import Base, ExcepcionOperativa, LecturaScore, LecturaTemperatura, ResultadoCalidad
from api.tests.conftest import token
from api.tests.test_fase3 import A, GENEALOGIA_OK, _libro, lectura
from ml import m02
from ml.features import marcar_serie

EJEMPLO = os.path.join(os.path.dirname(__file__), "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
LIMA = "America/Lima"


def lima(t):
    return pd.Timestamp(t).tz_convert(LIMA).strftime("%d %H:%M")


@pytest.fixture(scope="module")
def ejemplo():
    """Una base con el EJEMPLO importado y la cadena de frío ya calculada (se calcula sola al importar por HTTP; aquí se llama directo)."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        importar(s, [("e.xlsx", open(EJEMPLO, "rb").read())], "ds")
        frio.recalcular(s)
        yield s


def alertas(s, tipo=None):
    q = select(ExcepcionOperativa).where(ExcepcionOperativa.origen.in_(frio.ORIGENES_DERIVADOS))
    if tipo:
        q = q.where(ExcepcionOperativa.tipo == tipo)
    return list(s.scalars(q.order_by(ExcepcionOperativa.ocurrido_en)))


# ------------------------------------------------------------------ aceptación con el EJEMPLO
def test_ejemplo_ai_m02_avisa_hacia_las_0240_y_la_regla_hacia_las_0425_hora_de_lima(ejemplo):
    (anom,) = [a for a in alertas(ejemplo, "ANOMALIA_SUGERIDA")]
    (umbral,) = [a for a in alertas(ejemplo, "UMBRAL_TEMPERATURA")]
    assert anom.punto == umbral.punto == "CAM-OLM-01"
    assert "15 02:30" <= lima(anom.ocurrido_en) <= "15 02:50"  # AI-M02 hacia las 02:40 (hora de Lima)
    assert lima(umbral.ocurrido_en) == "15 04:25"  # la regla de > 2,0 °C durante ≥ 15 min
    assert 90 <= umbral.ml_anticipo_min <= 115  # ≈ 105 min desde que empezó la desviación (02:40), 95 desde el aviso (02:50)
    assert anom.origen == "AI-M02" and anom.model_version == m02.MODEL_VERSION and umbral.origen == "REGLA"


def test_ejemplo_prefrio_lento_en_tun_olm_01_y_ninguna_alerta_falsa(ejemplo):
    (p,) = alertas(ejemplo, "PREFRIO_LENTO")
    assert p.punto == "TUN-OLM-01" and p.zona == "TUNEL" and lima(p.inicio).startswith("14 21:")
    # exactamente 3 alertas: nada en CAM-OLM-02 (pico suelto y 36 lecturas sin zona), CAM-ICA-01 (silencio), contenedores ni TUN-ICA-01
    assert sorted((a.tipo, a.punto) for a in alertas(ejemplo)) == sorted(
        [("ANOMALIA_SUGERIDA", "CAM-OLM-01"), ("UMBRAL_TEMPERATURA", "CAM-OLM-01"), ("PREFRIO_LENTO", "TUN-OLM-01")])


def test_la_regla_de_umbral_no_se_aplica_en_el_tunel(ejemplo):
    # el túnel del ejemplo llega a 16 °C durante horas y no genera ninguna alerta de umbral
    assert not [a for a in alertas(ejemplo, "UMBRAL_TEMPERATURA") if a.zona == "TUNEL" or a.punto.startswith("TUN")]
    assert frio.ZONAS_UMBRAL == ("CAMARA", "CONTENEDOR")
    x = pd.Series([16.0] * 20, index=pd.date_range("2026-10-14", periods=20, freq="5min", tz="UTC"))
    assert frio.regla_umbral(x, 5)  # la función en sí detectaría el exceso…
    df = pd.DataFrame(dict(punto="TUN-X", zona="TUNEL", fecha_hora=x.index, valor=x.values, anomala=False))
    assert m02.mediana_por_instante(df).shape[0] == 20  # …pero recalcular() solo la llama para CAMARA y CONTENEDOR (ver el test anterior)


def test_las_alertas_traen_los_lotes_presentes_segun_eventos_e6_e7(ejemplo):
    umbral = alertas(ejemplo, "UMBRAL_TEMPERATURA")[0]
    assert "PAL-OLM-1014-001" in {l["codigo_local"] for l in umbral.lotes_presentes}
    prefrio = alertas(ejemplo, "PREFRIO_LENTO")[0]
    assert prefrio.lotes_presentes and all(l["lot_id"] for l in prefrio.lotes_presentes)


def test_puntajes_se_guardan_con_la_version_del_modelo(ejemplo):
    n, versiones = ejemplo.execute(select(func.count(), func.count(func.distinct(LecturaScore.model_version)))).one()
    assert n > 0 and versiones == 1 and ejemplo.scalar(select(LecturaScore.model_version).limit(1)) == m02.MODEL_VERSION
    assert not ejemplo.scalar(select(func.count()).select_from(LecturaScore).where(LecturaScore.punto.like("TUN%")))  # túnel: sin puntaje de nivel


# ------------------------------------------------------------------ AI-M01 completo: marcas que nunca tocan el valor
def _marcas(ejemplo):
    df = frio.cargar(ejemplo)
    return df, {m: df[df[m]] for m in ("salto_imposible", "hora_sin_zona", "silencio")}


def test_ai_m01_salto_imposible_hora_sin_zona_y_silencio(ejemplo):
    df, m = _marcas(ejemplo)
    (salto,) = m["salto_imposible"].to_dict("records")  # el 8,52 °C de PT-OLM-C2-S3 (una sola lectura; la que vuelve a lo normal no se marca)
    assert (salto["punto"], salto["equipo"], salto["valor"]) == ("CAM-OLM-02", "PT-OLM-C2-S3", 8.52)
    assert len(m["hora_sin_zona"]) == 36 and set(m["hora_sin_zona"]["equipo"]) == {"PT-OLM-C2-S1"}
    (sil,) = m["silencio"].to_dict("records")
    assert sil["punto"] == "CAM-ICA-01" and sil["equipo"] == "CB-ICA-C1-T1" and sil["silencio_min"] == 45
    assert not (df[(df["zona"] == "TUNEL")]["salto_imposible"]).any()  # en el túnel un salto es una carga normal


def test_las_marcas_no_modifican_el_valor_medido(ejemplo):
    antes = sorted(ejemplo.scalars(select(LecturaTemperatura.valor_c).where(LecturaTemperatura.import_id.is_not(None))))
    frio.recalcular(ejemplo)
    despues = sorted(ejemplo.scalars(select(LecturaTemperatura.valor_c).where(LecturaTemperatura.import_id.is_not(None))))
    assert antes == despues and 8.52 in despues  # el pico sigue guardado tal cual


# ------------------------------------------------------------------ regla de umbral y AI-M02 son independientes
def test_si_ai_m02_falla_la_regla_sigue_y_el_estado_dice_modelo_no_disponible(ejemplo, monkeypatch):
    def roto(*_a, **_k):
        raise RuntimeError("servicio caído")
    monkeypatch.setattr(m02, "puntajes", roto)
    r = frio.recalcular(ejemplo)
    assert r["m02"]["disponible"] is False and "servicio caído" in r["m02"]["error"]
    assert [a.tipo for a in alertas(ejemplo, "UMBRAL_TEMPERATURA")] == ["UMBRAL_TEMPERATURA"]  # la regla sigue funcionando
    assert frio.estado_m02(ejemplo)["disponible"] is False
    monkeypatch.undo()
    assert frio.recalcular(ejemplo)["m02"]["disponible"] is True and len(alertas(ejemplo)) == 3


def test_regla_de_umbral_pide_15_minutos_seguidos():
    t = pd.date_range("2026-10-14", periods=12, freq="5min", tz="UTC")
    corta = pd.Series([0.5, 2.4, 2.4, 0.5] + [0.5] * 8, index=t)  # 10 min por encima: no alerta
    larga = pd.Series([0.5, 2.4, 2.4, 2.4] + [0.5] * 8, index=t)  # 15 min: alerta en la tercera lectura
    assert frio.regla_umbral(corta, 5) == []
    (ep,) = frio.regla_umbral(larga, 5)
    assert ep["alertado_en"] == t[3] and ep["inicio"] == t[1]
    justo = pd.Series([0.5, 2.0, 2.0, 2.0, 2.0] + [0.5] * 7, index=t)  # exactamente 2,0 no es «más de 2,0»
    assert frio.regla_umbral(justo, 5) == []


def test_ai_m02_ignora_un_pico_suelto_de_un_sensor(ejemplo):
    # CAM-OLM-02 tiene un 8,52 en un solo sensor: la mediana de los 3 sensores no se mueve y no hay anomalía
    assert not [a for a in alertas(ejemplo) if a.punto == "CAM-OLM-02"]


# ------------------------------------------------------------------ PR-06: nada cambia el estado de Calidad
def test_ni_la_alerta_ni_ai_m02_cambian_el_estado_de_calidad(ejemplo):
    from api import estado
    qa_antes = [(r.qa_id, r.estado, r.decidido_en) for r in ejemplo.scalars(select(ResultadoCalidad).order_by(ResultadoCalidad.qa_id))]
    efectivo_antes = estado.estados(ejemplo, ["OLM01-01M4Y004G0Q9G8XE6SZAEAVSNT", "OLM01-01M4XWJ8W0T891WB09B9Y73MY6"])
    frio.recalcular(ejemplo)
    assert [(r.qa_id, r.estado, r.decidido_en) for r in ejemplo.scalars(select(ResultadoCalidad).order_by(ResultadoCalidad.qa_id))] == qa_antes
    assert estado.estados(ejemplo, ["OLM01-01M4Y004G0Q9G8XE6SZAEAVSNT", "OLM01-01M4XWJ8W0T891WB09B9Y73MY6"]) == efectivo_antes
    # el pallet 001 estaba en CAM-OLM-01 durante la alerta y su estado de Calidad no es HOLD por eso
    assert estado.estados(ejemplo, ["OLM01-01M4XWJ8W0T891WB09B9Y73MY6"])["OLM01-01M4XWJ8W0T891WB09B9Y73MY6"]["estado"] != "HOLD"


def test_las_rutas_de_frio_no_escriben_calidad(client):
    escritura = [(m, r.path) for r in client.app.routes for m in getattr(r, "methods", set()) if m in {"POST", "PUT", "PATCH", "DELETE"}]
    assert sorted(p for _, p in escritura if p.startswith("/frio")) == ["/frio/alertas/{alerta_id}/cierre", "/frio/recalcular"]  # (el cierre es de la Fase 7)
    assert not [x for x in escritura if "calidad" in x[1].lower() and not x[1].startswith("/alertas")]


# ------------------------------------------------------------------ HTTP
@pytest.fixture(scope="module")
def c(client):
    r = client.post("/import", headers=token(client, "datasteward"),
                    files=[("archivos", ("e.xlsx", open(EJEMPLO, "rb").read(),
                                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))])
    assert r.status_code == 200
    return client, r.json()


def test_http_importar_calcula_la_cadena_de_frio_y_la_pantalla_la_lee(c):
    client, r = c
    if not r.get("repetido"):  # (otro módulo pudo importarlo antes con la misma base de la sesión)
        assert r["cadena_frio"]["alertas"] == 3 and r["cadena_frio"]["m02"]["disponible"] is True
    h = token(client, "planta")
    p = client.get("/frio/puntos", headers=h).json()
    assert {x["punto"] for x in p["items"]} >= {"CAM-OLM-01", "TUN-OLM-01", "CONT-MSKU7781230"} and p["m02"]["disponible"] is True
    assert {x["punto"]: x["umbral_aplica"] for x in p["items"]}["TUN-OLM-01"] is False
    s = client.get("/frio/serie?punto=CAM-OLM-01", headers=h).json()
    assert s["umbral_c"] == 2.0 and len(s["sensores"]) == 3 and s["mediana"] and any(m["score"] is not None for m in s["mediana"])
    assert {a["tipo"] for a in s["alertas"]} == {"ANOMALIA_SUGERIDA", "UMBRAL_TEMPERATURA"}
    umbral = [a for a in s["alertas"] if a["tipo"] == "UMBRAL_TEMPERATURA"][0]
    assert 90 <= umbral["ml_anticipo_min"] <= 115 and umbral["lotes_presentes"]
    assert client.get("/frio/serie?punto=TUN-OLM-01", headers=h).json()["umbral_c"] is None  # sin umbral en el túnel
    assert client.get("/frio/serie?punto=NO-EXISTE", headers=h).status_code == 404
    assert client.get("/frio/alertas?tipo=PREFRIO_LENTO", headers=h).json()["total"] == 1
    assert client.post("/frio/recalcular", headers=h).status_code == 403  # planta no recalcula
    assert client.post("/frio/recalcular", headers=token(client, "calidad")).status_code == 200
    assert client.get("/salud").json()["fase"] >= 6
