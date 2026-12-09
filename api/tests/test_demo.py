from api.tests.conftest import token

TIPOS_DATO = {"VALOR_IMPOSIBLE", "SENSOR_PEGADO", "SIN_LECTURA", "ATIPICO"}


def test_casos_demo_dan_el_resultado_esperado(client):
    h = token(client, "calidad")
    ok = client.get("/lotes/DEMO-OK", headers=h).json()
    assert ok["prediccion"]["semaforo"] == "VERDE" and ok["prediccion"]["dato_confiable"]

    espera = client.get("/lotes/DEMO-ESPERA", headers=h).json()
    assert espera["prediccion"]["semaforo"] == "ROJO"
    assert "antes del túnel" in espera["prediccion"]["razones"][0]["texto"]

    frio = client.get("/lotes/DEMO-FRIO", headers=h).json()
    assert frio["prediccion"]["semaforo"] == "ROJO"
    assert any("Pulpa" in r["texto"] and r["efecto"] == "sube" for r in frio["prediccion"]["razones"])

    sensor = client.get("/lotes/DEMO-SENSOR", headers=h).json()
    assert sensor["prediccion"]["dato_confiable"] is False
    assert TIPOS_DATO & {a["tipo"] for a in sensor["alertas"]}


def test_pallet_hereda_su_estado_a_las_cajas(client):
    h = token(client, "planta")
    pallet = client.get("/lotes/DEMO-ESPERA", headers=h).json()
    cajas = pallet["genealogia"]["cajas"]
    assert len(cajas) > 0
    lot_id = pallet["lote"]["lot_id"]  # Fase 1: el id real es un ULID; "DEMO-ESPERA" es su alias
    assert pallet["lote"]["alias_id"] == "DEMO-ESPERA"
    assert all(c["semaforo"] == "ROJO" and c["heredado_de"] == lot_id for c in cajas)
    caja = client.get(f"/lotes/{cajas[0]['caja_id']}", headers=h).json()
    assert caja["es_caja"] and caja["heredado_de"] == lot_id
    assert caja["prediccion"]["semaforo"] == "ROJO"


def test_planta_no_puede_decidir_alertas(client):
    alerta = client.get("/lotes/DEMO-SENSOR", headers=token(client, "calidad")).json()["alertas"][0]
    r = client.post(f"/alertas/{alerta['alerta_id']}/decision", headers=token(client, "planta"),
                    json={"decision": "CONFIRMA", "comentario": "intento"})
    assert r.status_code == 403
    # Calidad sí puede, y queda registrado usuario y hora
    r = client.post(f"/alertas/{alerta['alerta_id']}/decision", headers=token(client, "calidad"),
                    json={"decision": "CONFIRMA", "comentario": "sensor revisado"})
    assert r.status_code == 200
    assert r.json()["decision"]["usuario"] == "calidad" and r.json()["decision"]["fecha"]
    # No existe una operación para liberar lotes
    assert not any("liberar" in ruta.path for ruta in client.app.routes)


def test_trazabilidad_etapas_origen_y_destino(client):
    h = token(client, "planta")
    d = client.get("/lotes/DEMO-ESPERA", headers=h).json()
    codigos = [e["etapa"] for e in d["etapas"]]
    assert codigos == ["E1", "E2", "E3", "E4", "E5", "E6", "E7"]  # cada etapa una sola vez
    assert len(d["etapas"][0]["eventos"]) == 2  # E1 agrupa los 2 lotes de cosecha
    assert d["lote"]["etapa_actual"] == "E6" and [e["estado"] for e in d["etapas"]].count("actual") == 1
    assert d["lote"]["origen"].startswith("Fundo Olmos") and d["lote"]["destino"]
    resumen = client.get("/etapas", headers=h).json()
    assert all(e["total"] > 0 for e in resumen["etapas"])
    e6 = client.get("/etapas/E6/lotes?size=100", headers=h).json()
    assert e6["total"] == resumen["etapas"][5]["total"]
    assert all(l["etapa_actual"] == "E6" for l in e6["items"])


def test_donde_se_pierde_la_fruta_y_bandeja_de_alertas(client):
    h = token(client, "gerencia")
    panel = client.get("/panel", headers=h).json()
    etapas = {m["clave"]: m["pct"] for m in panel["merma_por_etapa"]}
    assert set(etapas) == {"seleccion", "espera", "camara"} and all(v > 0 for v in etapas.values())
    assert len(panel["merma_por_etapa_fundo"]) == 4
    bandeja = client.get("/alertas?estado=TODAS&size=100", headers=h).json()
    assert bandeja["total"] == sum(bandeja["conteo"].values())
    decididas = client.get("/alertas?estado=CONFIRMADA", headers=h).json()["items"]
    assert all(a["decision"] and a["decision"]["usuario"] == "calidad" for a in decididas)
