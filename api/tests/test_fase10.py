"""Fase 10 · seguridad de arranque (JWT_SECRET obligatorio, CORS restringido) y búsqueda de Lotes por ReferenciaLocal aprobada."""
import pathlib

import pytest

from api import seguridad
from api.tests.conftest import token
from api.tests.test_fase9 import ESPERADO, bd, c, lista  # noqa: F401  (fixtures y ayudas de la Fase 9)

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def leer(nombre):
    """README, compose y .env.example no van dentro de la imagen: se montan al correr las pruebas (ver README); si faltan, se omite."""
    p = RAIZ / nombre
    if not p.exists():
        pytest.skip(f"{nombre} no está en el contenedor (móntelo con -v para verificarlo)")
    return p.read_text(encoding="utf-8")


@pytest.mark.parametrize("malo", [None, "", "   ", "cambia-esta-clave-demo", "CAMBIE_ESTA_CLAVE", "cambie-lo-que-sea-1234567890", "corta"])
def test_sin_jwt_secret_valido_la_api_no_arranca(malo):
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        seguridad.validar_secreto(malo)


def test_una_clave_propia_se_acepta():
    assert seguridad.validar_secreto("  0123456789abcdef0123456789abcdef ") == "0123456789abcdef0123456789abcdef"
    assert seguridad.JWT_SECRET not in seguridad.PROHIBIDOS


def test_el_arranque_real_falla_sin_secreto():
    import subprocess
    import sys
    env = {k: v for k, v in __import__("os").environ.items() if k != "JWT_SECRET"}
    r = subprocess.run([sys.executable, "-c", "import api.seguridad"], cwd=RAIZ, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "JWT_SECRET" in r.stderr


def test_compose_exige_el_secreto_y_el_ejemplo_no_trae_una_clave_valida():
    assert "JWT_SECRET: \"${JWT_SECRET:?" in leer("docker-compose.yml")
    ejemplo = dict(l.split("=", 1) for l in leer(".env.example").splitlines() if "=" in l and not l.startswith("#"))
    with pytest.raises(RuntimeError):
        seguridad.validar_secreto(ejemplo["JWT_SECRET"])


def test_cors_no_es_comodin():
    from api.main import ORIGENES, app
    cors = [m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware"][0]
    assert "*" not in ORIGENES and "*" not in cors.kwargs["allow_origins"] and ORIGENES
    assert "PUT" not in cors.kwargs["allow_methods"] and "DELETE" not in cors.kwargs["allow_methods"]


def test_cors_responde_solo_a_los_origenes_permitidos(client):
    ok = client.options("/lotes", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    mal = client.options("/lotes", headers={"Origin": "http://sitio-malo.example", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in mal.headers


def test_los_usuarios_de_demo_documentados_existen_y_funcionan(client):
    texto = leer("README.md")
    for u in ("gerencia", "calidad", "planta", "datasteward"):
        assert f"`{u}`" in texto
        token(client, u)


# ------------------------------------------------------------------ búsqueda de Lotes por DO-07 aprobada
def buscar(c, q, **p):
    r = c.get("/lotes", params=dict(q=q, size=50, **p), headers=token(c, "gerencia"))
    assert r.status_code == 200
    return [i["lot_id"] for i in r.json()["items"]]


def test_la_busqueda_encuentra_el_lote_por_la_referencia_local_aprobada(c):
    h = token(c, "datasteward")
    it = lista(c)["OLM1 1014 J01"]
    assert buscar(c, "OLM1 1014 J01") == []  # antes de aprobar no se encuentra (el código escrito a mano no está en el lote)
    c.post(f"/correspondencias/{it['id']}/aprobar", headers=h, json={"lot_id": ESPERADO["OLM1 1014 J01"]})
    assert buscar(c, "OLM1 1014 J01") == [ESPERADO["OLM1 1014 J01"]]  # ahora sí, aunque el lote es de cosecha y no un pallet
    assert buscar(c, "olm1 1014") == [ESPERADO["OLM1 1014 J01"]]  # sin distinguir mayúsculas y por parte del código
    assert buscar(c, "OLM1 1014 J02") == []  # un código sin aprobar sigue sin encontrar nada
    assert buscar(c, "OLM1 1014 J01", tipo="PALLET") == []  # con un tipo explícito se respeta el tipo


def test_la_busqueda_no_encuentra_por_codigos_rechazados(c):
    h = token(c, "datasteward")
    c.post(f"/correspondencias/{lista(c)['OLM021014J4']['id']}/ninguno", headers=h)
    assert buscar(c, "OLM021014J4") == []
