"""Autenticación JWT y control por rol (compartido por main.py y las rutas de importación)."""
import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

JWT_SECRET = os.getenv("JWT_SECRET", "cambia-esta-clave-demo")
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
