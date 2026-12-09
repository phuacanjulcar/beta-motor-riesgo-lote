"""Al levantar: espera la BD, crea tablas, siembra usuarios, genera datos, entrena y predice."""
import hashlib
import os
import time

from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select, text

from api.db import SessionLocal, engine
from api.models import Base, Lote, ModeloVersion, Usuario

USUARIOS = [("gerencia", "Gerencia General", "gerencia"), ("calidad", "Jefatura de Calidad", "calidad"),
            ("planta", "Supervisión de Planta", "planta"), ("datasteward", "Data Steward", "data_steward")]


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    return salt.hex() + ":" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 100_000).hex()


def verificar_password(pw: str, h: str) -> bool:
    salt, dig = h.split(":")
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 100_000).hex() == dig


def esperar_bd(intentos=30):
    for _ in range(intentos):
        try:
            with engine.connect() as c:
                c.execute(text("SELECT 1"))
            return
        except Exception as e:
            print(f"Esperando la base de datos… ({type(e).__name__}: {str(e).splitlines()[0][:120]})", flush=True)
            time.sleep(2)
    raise RuntimeError("No se pudo conectar a la base de datos")


def migrar():
    """Lleva el esquema a la última migración de Alembic.

    - PostgreSQL vacío: aplica las migraciones.
    - PostgreSQL creado por db/schema.sql (que se genera desde los mismos modelos): solo marca la versión (stamp).
    - SQLite (pruebas y desarrollo local): crea las tablas desde los modelos y marca la versión.
    """
    cfg = Config("alembic.ini")
    tablas = set(inspect(engine).get_table_names())
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
        if "alembic_version" not in tablas:
            command.stamp(cfg, "head")
    elif "alembic_version" in tablas:
        command.upgrade(cfg, "head")
    elif "lote" in tablas:
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")


def preparar():
    from data.sintetico import generar
    from ml.modelo import recalcular

    esperar_bd()
    migrar()
    with SessionLocal() as s:
        existentes = set(s.scalars(select(Usuario.usuario)))  # también agrega los usuarios nuevos a una base ya creada
        nuevos = [Usuario(usuario=u, nombre=n, rol=r, password_hash=hash_password("demo123"))
                  for u, n, r in USUARIOS if u not in existentes]
        if nuevos:
            s.add_all(nuevos)
            s.commit()
        if not s.scalar(select(func.count()).select_from(Lote)):
            t = time.time()
            print("Generando datos sintéticos…", generar(s), f"({time.time() - t:.0f}s)", flush=True)
        if not s.scalar(select(func.count()).select_from(ModeloVersion)):
            t = time.time()
            m = recalcular(s)
            print(m["mensaje"] if m.get("sin_historico") else f"Modelo entrenado: {m['modelo_elegido']} ({time.time() - t:.0f}s)",
                  flush=True)


if __name__ == "__main__":
    preparar()
