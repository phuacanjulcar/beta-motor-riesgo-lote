"""Autenticación JWT y control por rol (compartido por main.py y las rutas de importación)."""
import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

PROHIBIDOS = {"", "cambia-esta-clave-demo", "CAMBIE_ESTA_CLAVE", "changeme", "secret"}


def validar_secreto(valor: str | None) -> str:
    """JWT_SECRET es obligatorio (viene de .env): sin valor, con la clave de ejemplo o muy corto, la API no arranca."""
    v = (valor or "").strip()
    if v in PROHIBIDOS or v.upper().startswith("CAMBIE") or len(v) < 16:
        raise RuntimeError("Falta JWT_SECRET: copie .env.example a .env y ponga una clave propia de 16 caracteres o más "
                           "(por ejemplo: openssl rand -hex 32). La clave de ejemplo no se acepta.")
    return v


JWT_SECRET = validar_secreto(os.getenv("JWT_SECRET"))
bearer = HTTPBearer(auto_error=False)


def usuario_actual(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not cred:
        raise HTTPException(401, "Falta el token")
    try:
        return jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Token inválido o vencido")


def requiere(*roles):
    def dep(u: dict = Depends(usuario_actual)):
        if u["rol"] not in roles:
            raise HTTPException(403, f"Acción permitida solo para: {', '.join(roles)}")
        return u
    return dep
