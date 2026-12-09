"""Fase 2 · Importador Excel/CSV (A1, A6, G1 · GAP-A01, GAP-T08)."""
import csv
import io
import os

import openpyxl
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from api.importador import HOJAS, ErrorImportacion, importar
from api.models import (CodigoSinVincular, Contenedor, EventoLote, ExcepcionOperativa, GenealogiaLote, ImportFila, Importacion,
                        LecturaTemperatura, Lote, Base, ResultadoCalidad)
from api.tests.conftest import token

AQUI = os.path.dirname(__file__)
PLANTILLA = os.path.join(AQUI, "..", "plantillas", "Beta_Captura_Diaria_PLANTILLA.xlsx")
EJEMPLO = os.path.join(AQUI, "fixtures", "Beta_Captura_Diaria_EJEMPLO.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ESPERADO = {"Lotes": 20, "Eventos": 61, "Genealogia": 15, "Calidad": 7, "Lecturas": 5349, "Contenedores": 2,
            "CodigosSinVincular": 7, "Excepciones": 1}


def _bytes(ruta):
    with open(ruta, "rb") as f:
        return f.read()


@pytest.fixture()
def bd():
    """Una base vacía por prueba: estas pruebas no tocan los datos sintéticos de la sesión."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def _cuenta(s, modelo, *where):
    return s.scalar(select(func.count()).select_from(modelo).where(*where))


# ------------------------------------------------------------------ la plantilla tal cual
def test_plantilla_vacia_se_acepta_tal_cual(bd):
    r = importar(bd, [("Beta_Captura_Diaria_PLANTILLA.xlsx", _bytes(PLANTILLA))], "ds")
    assert r["sin_datos"] is True and r["import_id"] is None and "Sin datos" in r["mensaje"]
    assert set(r["hojas"]) == set(HOJAS) and len(r["hojas"]) == 8  # reconoce las 8 hojas DO-01..DO-08
    assert r["hojas_ignoradas"] == ["Instrucciones"] and r["hojas_faltantes"] == [] and r["estructura"] == []
    assert all(h["leidas"] == 0 for h in r["hojas"].values())
    assert _cuenta(bd, Importacion) == 0 and _cuenta(bd, Lote) == 0  # no deja rastro


# ------------------------------------------------------------------ el ejemplo
def test_ejemplo_carga_sin_errores_y_registra_todas_las_filas(bd):
    r = importar(bd, [("Beta_Captura_Diaria_EJEMPLO.xlsx", _bytes(EJEMPLO))], "ds")
    assert r["sin_datos"] is False and r["repetido"] is False and r["estructura"] == []
    assert {h: v["leidas"] for h, v in r["hojas"].items()} == ESPERADO  # 20 · 61 · 15 · 7 · 5 349 …
    assert r["totales"]["leidas"] == sum(ESPERADO.values()) == _cuenta(bd, ImportFila)  # ninguna fila se pierde
    assert r["hojas_ignoradas"] == ["Instrucciones"]


def test_ejemplo_las_fallas_puestas_a_proposito_quedan_reportadas_no_borradas(bd):
    r = importar(bd, [("e.xlsx", _bytes(EJEMPLO))], "ds")
    assert r["hallazgos_por_regla"] == {"DQ-05": 36, "DQ-03": 2, "DQ-06": 1, "DQ-02": 1, "DQ-04": 1}
    # DQ-03 ×2 (sin rol; hora sin zona) y DQ-06 ×1 (event_id duplicado): no pasan a la tabla, pero quedan con sus valores originales
    assert r["hojas"]["Eventos"]["leidas"] == 61 and r["hojas"]["Eventos"]["cargadas"] == 58 == _cuenta(bd, EventoLote)
    malas = bd.scalars(select(ImportFila).where(ImportFila.estado == "NO_CARGADA")).all()
    assert sorted((f.hoja, h["regla"]) for f in malas for h in f.hallazgos) == [
        ("Eventos", "DQ-03"), ("Eventos", "DQ-03"), ("Eventos", "DQ-06"), ("Genealogia", "DQ-02")]
    assert all(f.datos and f.hallazgos for f in malas)
    por_clave = {f.clave: f for f in malas}
    assert por_clave["EV-1014-0049"].datos["ocurrido_en"] == "2026-10-15 00:10"  # el valor original, sin corregir
    # DQ-02: relación con un padre que no existe → no se inventa el padre
    assert r["hojas"]["Genealogia"]["cargadas"] == 14 == _cuenta(bd, GenealogiaLote)
    # DQ-04: la decisión de STK-05 se carga MARCADA y su rol queda visible (no cuenta como autoridad de Calidad)
    assert r["hojas"]["Calidad"]["cargadas"] == 7
    assert sorted(c.decidido_rol for c in bd.scalars(select(ResultadoCalidad))) == ["STK-04"] * 6 + ["STK-05"]
    # DQ-05: 36 lecturas sin zona → cargadas, marcadas, con el valor °C intacto
    assert r["hojas"]["Lecturas"]["cargadas"] == 5349 and _cuenta(bd, LecturaTemperatura, LecturaTemperatura.hora_sin_zona) == 36


def test_ejemplo_objetos_y_derivados(bd):
    importar(bd, [("e.xlsx", _bytes(EJEMPLO))], "ds")
    assert (_cuenta(bd, Lote), _cuenta(bd, Contenedor), _cuenta(bd, CodigoSinVincular), _cuenta(bd, ExcepcionOperativa)) == (20, 2, 7, 1)
    assert all(l.import_id and l.alias_id is None for l in bd.scalars(select(Lote)))
    # fuente normalizada al código; el texto original sigue en import_fila
    assert {l.fuente for l in bd.scalars(select(Lote))} == {"SRC-01", "SRC-06", "SRC-07"}
    fila = bd.scalar(select(ImportFila).where(ImportFila.hoja == "Lotes").order_by(ImportFila.fila))
    assert fila.datos["fuente"].startswith("SRC-01 ") and fila.estado == "CARGADA"
    # etapa y contenedor derivados de los eventos y de la genealogía (como en los datos sintéticos)
    pallets = bd.scalars(select(Lote).where(Lote.tipo == "PALLET")).all()
    assert sorted(p.etapa_actual for p in pallets) == ["E6"] + ["E7"] * 5
    assert {p.contenedor_id for p in pallets if p.etapa_actual == "E7"} == {"MSKU7781230", "CMAU5521908"}
    # las lecturas importadas no traen lote (IF-03): el lote se deduce por punto y hora en la Fase 6
    assert _cuenta(bd, LecturaTemperatura, LecturaTemperatura.lot_id.is_not(None)) == 0
    assert bd.scalar(select(Lote).where(Lote.fundo == "FND-OLM-01;FND-OLM-02")) is not None  # un proceso junta dos fundos


# ------------------------------------------------------------------ idempotencia
def test_importar_dos_veces_el_mismo_archivo_no_duplica(bd):
    datos = [("e.xlsx", _bytes(EJEMPLO))]
    primera = importar(bd, datos, "ds")
    antes = {m.__name__: _cuenta(bd, m) for m in (Lote, EventoLote, GenealogiaLote, ResultadoCalidad, LecturaTemperatura, ImportFila)}
    segunda = importar(bd, datos, "ds")
    assert segunda["repetido"] is True and segunda["import_id"] == primera["import_id"]
    assert {m.__name__: _cuenta(bd, m) for m in (Lote, EventoLote, GenealogiaLote, ResultadoCalidad, LecturaTemperatura, ImportFila)} == antes
    assert _cuenta(bd, Importacion) == 1


def test_mismas_filas_en_otro_archivo_se_omiten_y_los_cambios_no_sobrescriben(bd):
    importar(bd, [("e.xlsx", _bytes(EJEMPLO))], "ds")
    wb = openpyxl.load_workbook(EJEMPLO)
    wb["Instrucciones"]["A40"] = "otro archivo, mismas filas"  # distinta huella, mismos datos
    buf = io.BytesIO()
    wb.save(buf)
    r = importar(bd, [("reenvio.xlsx", buf.getvalue())], "ds")
    assert r["repetido"] is False
    h = r["hojas"]
    assert h["Lotes"]["ya_existian"] == 20 and h["Lecturas"]["ya_existian"] == 5349 and h["Lotes"]["cargadas"] == 0
    assert (_cuenta(bd, Lote), _cuenta(bd, LecturaTemperatura), _cuenta(bd, EventoLote)) == (20, 5349, 58)
    # mismo lot_id con datos distintos: NO se sobrescribe, se reporta como conflicto
    wb = openpyxl.load_workbook(EJEMPLO)
    wb["Lotes"]["H3"] = 99999  # kg
    wb["Lotes"]["G3"] = "2026-10-20T08:00:00Z"  # fecha_creacion distinta
    buf = io.BytesIO()
    wb.save(buf)
    r = importar(bd, [("cambio.xlsx", buf.getvalue())], "ds")
    assert r["hojas"]["Lotes"]["no_cargadas"] == 1 and r["hallazgos_por_regla"].get("CONFLICTO") == 1
    assert bd.scalar(select(Lote.kg).order_by(Lote.fecha_creacion).limit(1)) != 99999


# ------------------------------------------------------------------ CSV y estructura
def test_csv_equivalente_una_hoja_por_archivo(bd):
    wb = openpyxl.load_workbook(EJEMPLO, read_only=True)
    archivos = []
    for hoja in ("Contenedores", "Lotes"):
        out = io.StringIO()
        csv.writer(out).writerows(wb[hoja].iter_rows(values_only=True))
        archivos.append((f"{hoja}.csv", out.getvalue().encode("utf-8")))
    r = importar(bd, archivos, "ds")
    assert (r["hojas"]["Lotes"]["cargadas"], r["hojas"]["Contenedores"]["cargadas"]) == (20, 2)
    assert r["hojas_faltantes"] and "Eventos" in r["hojas_faltantes"]


def test_hoja_sin_encabezados_se_reporta_sin_romper(bd):
    wb = openpyxl.load_workbook(EJEMPLO)
    del wb["Genealogia"]  # hoja ausente
    ws = wb["Calidad"]
    ws["A2"], ws["B2"] = "id", "lote"  # encabezados cambiados
    buf = io.BytesIO()
    wb.save(buf)
    r = importar(bd, [("roto.xlsx", buf.getvalue())], "ds")
    assert "Genealogia" in r["hojas_faltantes"]
    assert [e["hoja"] for e in r["estructura"]] == ["Calidad"] and r["estructura"][0]["regla"] == "ESTRUCTURA"
    assert r["hojas"]["Lotes"]["cargadas"] == 20  # lo demás sí se carga


def test_archivo_ilegible_da_error_controlado(bd):
    with pytest.raises(ErrorImportacion):
        importar(bd, [("basura.xlsx", b"PK\x03\x04esto no es un excel")], "ds")
    with pytest.raises(ErrorImportacion):
        importar(bd, [("notas.txt", b"hola")], "ds")


# ------------------------------------------------------------------ HTTP: roles, plantilla, hallazgos
def test_solo_el_data_steward_importa(client):
    f = [("archivos", ("p.xlsx", _bytes(PLANTILLA), XLSX))]
    for rol in ("gerencia", "calidad", "planta"):
        assert client.post("/import", files=f, headers=token(client, rol)).status_code == 403
    assert client.post("/import", files=f).status_code == 401


def test_descargar_plantilla_y_reimportarla_por_http(client):
    h = token(client, "datasteward")
    r = client.get("/import/plantilla", headers=h)
    assert r.status_code == 200 and r.content == _bytes(PLANTILLA)
    vacia = client.post("/import", files=[("archivos", ("Beta_Captura_Diaria_PLANTILLA.xlsx", r.content, XLSX))], headers=h)
    assert vacia.status_code == 200 and vacia.json()["sin_datos"] is True  # "sin datos", no error 500
    mala = client.post("/import", files=[("archivos", ("x.xlsx", b"PK\x03\x04no", XLSX))], headers=h)
    assert mala.status_code == 422


def test_importar_ejemplo_por_http_y_no_rompe_el_resto_de_la_app(client):
    h = token(client, "datasteward")
    ej = _bytes(EJEMPLO)
    r = client.post("/import", files=[("archivos", ("Beta_Captura_Diaria_EJEMPLO.xlsx", ej, XLSX))], headers=h)
    assert r.status_code == 200
    j = r.json()
    assert j["totales"]["leidas"] == sum(ESPERADO.values()) and j["totales"]["no_cargadas"] == 4
    assert client.post("/import", files=[("archivos", ("otra.xlsx", ej, XLSX))], headers=h).json()["repetido"] is True

    hallazgos = client.get(f"/import/{j['import_id']}/hallazgos?regla=DQ-06", headers=h).json()
    assert hallazgos["total"] == 1 and hallazgos["items"][0]["hoja"] == "Eventos" and hallazgos["items"][0]["fila"] == 58
    assert client.get(f"/import/{j['import_id']}/hallazgos?solo_no_cargadas=true", headers=h).json()["total"] == 4
    assert client.get("/import", headers=token(client, "gerencia")).json()["items"][0]["import_id"] == j["import_id"]
    assert client.get("/import/NO-EXISTE", headers=h).status_code == 404

    # el lote importado se consulta como cualquier otro, sin predicción (AI-M04 se entrena solo con datos sintéticos)
    with __import__("api.db", fromlist=["SessionLocal"]).SessionLocal() as s:
        pallet = s.scalar(select(Lote).where(Lote.import_id == j["import_id"], Lote.tipo == "PALLET", Lote.etapa_actual == "E7"))
    d = client.get(f"/lotes/{pallet.lot_id}", headers=token(client, "calidad"))
    assert d.status_code == 200 and d.json()["prediccion"] is None and d.json()["lote"]["etapa_actual"] == "E7"
    # reentrenar el modelo con datos importados en la base NO debe fallar ni usarlos
    rec = client.post("/modelo/recalcular", headers=token(client, "gerencia"))
    assert rec.status_code == 200 and rec.json()["modelo_elegido"]
    pred = client.get("/lotes?size=1", headers=token(client, "gerencia")).json()
    assert pred["total"] > 1000 and all(not i["lot_id"].startswith("OLM02-01M4") for i in pred["items"])
