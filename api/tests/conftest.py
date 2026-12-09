"""Las pruebas usan una base SQLite temporal propia (no tocan la base de la demo)."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["JWT_SECRET"] = "clave-de-pruebas-solo-para-pytest-0123456789"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from api.bootstrap import preparar
    from api.main import app

    preparar()  # genera datos, entrena y predice
    return TestClient(app)


def token(client, usuario):
    r = client.post("/login", json={"usuario": usuario, "password": "demo123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}
