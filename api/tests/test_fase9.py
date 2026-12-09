"""Fase 9 · AI-M03: sugerencias de correspondencia código local → lot_id; DO-07 solo con la aprobación del Data Steward.
También: rótulos de los tipos de merma M1–M4 según A-06."""
import os
import tempfile
from datetime import date

import pytest
from fastapi import Request
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from api import merma
from api.db import get_session
from api.importador import importar
from api.models import Base, CodigoSinVincular, ReferenciaLocal, ResultadoCalidad
from api.tests.conftest import token
from ml import m03

EJEMPLO = os.path.join(os.path.dirname(__file__), "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
ESPERADO = {  # código escrito a mano → lote de cosecha correcto
    "OLM1 1014 J01": "OLM01-01M4X13BW0M9S346Q3D25VT4F5", "OLM1 1014 J02": "OLM01-01M4X5CPD037E3S3E28JT97KB6",
    "OLM2 1014 J03": "OLM02-01M4X9P0Y0CQ643DZVMXXQKFBF", "OLM021014J4": "OLM02-01M4XDZBF0KZNWJ47TAN9ZT24M",
    "olm011014j5": "OLM01-01M4X4H7G0PZX45HY43KWJRP1X", "ICA011014J6": "ICA01-01M4X8TJ107Z3DJ8FSSZ5AWSH8",
}
SIN_CANDIDATO = "OLM9-1014-J77"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture()
def bd():
    """Base propia con el EJEMPLO importado (no toca la base compartida de las demás pruebas)."""
    engine = create_engine(f"sqlite:///{tempfile.mkdtemp()}/c.db", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        importar(s, [("e.xlsx", open(EJEMPLO, "rb").read())], "ds")
    yield sessionmaker(engine)
    engine.dispose()


@pytest.fixture()
def c(client, bd):
    from api.main import app

    def _sesion(request: Request):
        if request.url.path == "/login":  # el login usa la base compartida (usuarios); lo demás, la base propia de la prueba
            yield from get_session()
            return
        with bd() as s:
            yield s
    app.dependency_overrides[get_session] = _sesion
    yield client
    app.dependency_overrides.pop(get_session, None)


def lista(c, h=None):
    r = c.get("/correspondencias", headers=h or token(c, "datasteward"))
    assert r.status_code == 200
    return {i["codigo_local"]: i for i in r.json()["items"]}


# ------------------------------------------------------------------ AI-M03 (la función)
def test_normaliza_y_separa_el_codigo_escrito_a_mano():
    assert m03.partes("OLM1 1014 J01") == m03.partes("olm011014j1") == ("OLM", 1, "1014", "J", 1) == m03.partes("OLM01-1014-J01")
    assert m03.puntaje_codigo("OLM021014J4", "OLM02-1014-J04") == 1.0
    assert m03.puntaje_codigo("???", "OLM01-1014-J01") < m03.UMBRAL


def test_sin_umbral_no_hay_candidatas_y_se_limita_a_tres():
    cod = dict(codigo_local="OLM1 1014 J01", fundo="FND-OLM-01", variedad="Biloxi", fecha=date(2026, 10, 14), kg=458)
    lotes = [dict(lot_id=f"L{i}", codigo_local=f"OLM01-1014-J0{i}", fundo="FND-OLM-01", variedad="Biloxi", kg=458 + i, fecha=date(2026, 10, 14)) for i in range(1, 7)]
    r = m03.proponer(cod, lotes)
    assert len(r) <= 3 and r[0]["lot_id"] == "L1" and all(x["confianza"] >= m03.UMBRAL for x in r)
    assert [x["confianza"] for x in r] == sorted((x["confianza"] for x in r), reverse=True)
    assert m03.proponer(dict(cod, codigo_local="XXXX"), lotes) == []
    assert m03.proponer(cod, lotes, excluir={"L1"})[0]["lot_id"] != "L1"


# ------------------------------------------------------------------ EJEMPLO: 6 acertadas + 1 sin candidato confiable
def test_ejemplo_la_candidata_correcta_va_primero_y_el_septimo_no_tiene_candidato_confiable(c):
    items = lista(c)
    assert len(items) == 7
    for codigo, lot in ESPERADO.items():
        cand = items[codigo]["candidatos"]
        assert cand and cand[0]["lot_id"] == lot and cand[0]["confianza"] >= 0.9 and len(cand) <= 3, codigo
    s7 = items[SIN_CANDIDATO]
    assert s7["candidatos"] == [] and s7["sin_candidato_confiable"] is True


def test_la_respuesta_declara_que_no_es_un_modelo_entrenado(c):
    m = c.get("/correspondencias", headers=token(c, "datasteward")).json()["modelo"]
    assert m["version"] == "AI-M03-reglas-v1" and "no un modelo entrenado" in m["tipo"] and "solo sugiere" in m["aviso"]


# ------------------------------------------------------------------ sin aprobación no hay DO-07
def test_listar_y_sugerir_no_crea_ninguna_correspondencia(c, bd):
    for _ in range(2):
        lista(c)
    with bd() as s:
        assert s.scalar(select(func.count()).select_from(ReferenciaLocal)) == 0
        assert s.scalar(select(func.count()).select_from(CodigoSinVincular).where(CodigoSinVincular.estado != "PENDIENTE")) == 0


def test_aprobar_crea_do07_con_quien_aprobo_y_cuando_y_no_cambia_la_calidad(c, bd):
    h = token(c, "datasteward")
    it = lista(c)["OLM1 1014 J01"]
    with bd() as s:
        calidad_antes = s.scalar(select(func.count()).select_from(ResultadoCalidad))
    r = c.post(f"/correspondencias/{it['id']}/aprobar", headers=h, json={"lot_id": ESPERADO["OLM1 1014 J01"]})
    assert r.status_code == 200 and r.json()["estado"] == "APROBADO" and r.json()["confianza"] >= 0.9
    with bd() as s:
        ref = s.scalars(select(ReferenciaLocal)).one()
        assert (ref.codigo_local, ref.lot_id, ref.aprobado_por) == ("OLM1 1014 J01", ESPERADO["OLM1 1014 J01"], "datasteward") and ref.aprobado_en
        assert s.scalar(select(func.count()).select_from(ResultadoCalidad)) == calidad_antes  # PR-06
    # una decisión no se cambia
    assert c.post(f"/correspondencias/{it['id']}/aprobar", headers=h, json={"lot_id": ESPERADO["OLM1 1014 J01"]}).status_code == 409
    assert c.post(f"/correspondencias/{it['id']}/ninguno", headers=h).status_code == 409


def test_el_lote_aprobado_ya_no_se_ofrece_a_otro_codigo(c):
    h = token(c, "datasteward")
    items = lista(c)
    c.post(f"/correspondencias/{items['OLM1 1014 J01']['id']}/aprobar", headers=h, json={"lot_id": ESPERADO["OLM1 1014 J01"]})
    for it in lista(c).values():
        assert all(x["lot_id"] != ESPERADO["OLM1 1014 J01"] for x in it.get("candidatos", []))


def test_no_se_puede_aprobar_un_lote_que_no_es_candidata(c, bd):
    h = token(c, "datasteward")
    items = lista(c)
    r = c.post(f"/correspondencias/{items['OLM1 1014 J01']['id']}/aprobar", headers=h, json={"lot_id": ESPERADO["ICA011014J6"]})
    assert r.status_code == 422
    r = c.post(f"/correspondencias/{items[SIN_CANDIDATO]['id']}/aprobar", headers=h, json={"lot_id": ESPERADO["OLM1 1014 J01"]})
    assert r.status_code == 422  # sin candidato confiable no se puede forzar una aprobación
    assert c.post(f"/correspondencias/{items['OLM1 1014 J01']['id']}/aprobar", headers=h, json={"lot_id": "NO-EXISTE"}).status_code == 422
    with bd() as s:
        assert s.scalar(select(func.count()).select_from(ReferenciaLocal)) == 0


def test_ninguno_descarta_sin_crear_correspondencia(c, bd):
    h = token(c, "datasteward")
    it = lista(c)["OLM021014J4"]
    r = c.post(f"/correspondencias/{it['id']}/ninguno", headers=h)
    assert r.status_code == 200 and r.json()["estado"] == "RECHAZADO" and r.json()["resuelto_por"] == "datasteward"
    with bd() as s:
        assert s.scalar(select(func.count()).select_from(ReferenciaLocal)) == 0
    assert c.post("/correspondencias/9999/ninguno", headers=h).status_code == 404


# ------------------------------------------------------------------ solo el Data Steward
@pytest.mark.parametrize("rol", ["gerencia", "calidad", "planta"])
def test_los_demas_roles_reciben_403_y_sin_token_401(c, rol):
    h = token(c, rol)
    assert c.get("/correspondencias", headers=h).status_code == 403
    assert c.post("/correspondencias/1/aprobar", headers=h, json={"lot_id": "x"}).status_code == 403
    assert c.post("/correspondencias/1/ninguno", headers=h).status_code == 403
    assert c.get("/correspondencias").status_code == 401


def test_la_unica_ruta_que_crea_referencia_local_es_aprobar():
    import pathlib
    raiz = pathlib.Path(__file__).resolve().parents[2]
    usos = [str(p.relative_to(raiz)) for d in ("api", "ml", "data") for p in (raiz / d).rglob("*.py")
            if "tests" not in p.parts and "ReferenciaLocal(" in p.read_text(encoding="utf-8") and p.name != "models.py"]
    assert usos == [os.path.join("api", "rutas_corresp.py")]
    from api.main import app
    ruta = [(m, r.path) for r in app.routes for m in getattr(r, "methods", set()) if r.path.startswith("/correspondencias") and m != "GET"]
    assert sorted(p for _, p in ruta) == ["/correspondencias/{cid}/aprobar", "/correspondencias/{cid}/ninguno"]
    assert not [r.path for r in app.routes if r.path.startswith("/referencias-locales") and getattr(r, "methods", set()) - {"GET", "HEAD"}]


# ------------------------------------------------------------------ rótulos M1–M4 (A-06)
def test_los_tipos_de_merma_llevan_el_rotulo_de_a06(bd):
    with bd() as s:
        k = merma.kpi(s)
    t = {x["tipo"]: x for x in k["por_tipo"]}
    assert (t["M1"]["nombre"], t["M1"]["etapas"]) == ("Pérdida de peso", ["E1", "E2", "E5", "E6"])
    assert (t["M2"]["nombre"], t["M2"]["etapas"]) == ("Descarte por calibre o defectos", ["E3"])
    assert (t["M3"]["nombre"], t["M3"]["etapas"]) == ("Retención por inocuidad", ["E4"])
    assert (t["M4"]["nombre"], t["M4"]["etapas"]) == ("Rechazo o devolución en destino", ["E7"])
    # el EJEMPLO trae 10 kg de M2 en E5: se muestran como hallazgo, no se corrigen
    assert k["fuera_de_etapa"] == [dict(etapa="E5", tipo="M2", merma_kg=10.0)] and k["merma_kg"] == 494


def test_ejemplo_por_http_como_xlsx_sigue_importando(client):
    h = token(client, "datasteward")
    assert client.post("/import", headers=h, files=[("archivos", ("e.xlsx", open(EJEMPLO, "rb").read(), XLSX))]).status_code in (200, 201)
