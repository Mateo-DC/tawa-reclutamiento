"""Primitivas de seguridad: Argon2id, JWT y tokens opacos (RNF-03, RNF-04)."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from api_core.core.config import obtener_configuracion
from api_core.core.errores import ErrorNegocio

# Argon2id con los parametros por defecto de argon2-cffi (perfil recomendado RFC 9106).
_hasher = PasswordHasher()
_hash_ficticio: str | None = None

TIPO_ACCESO = "acceso"
TIPO_PREAUTH_MFA = "preauth_mfa"
TIPO_PREAUTH_ENROLAR = "preauth_enrolar"


def ahora() -> datetime:
    return datetime.now(UTC)


def hashear_clave(clave: str) -> str:
    return _hasher.hash(clave)


def verificar_clave(hash_clave: str, clave: str) -> bool:
    try:
        return _hasher.verify(hash_clave, clave)
    except (VerificationError, InvalidHashError):
        return False


def necesita_rehash(hash_clave: str) -> bool:
    return _hasher.check_needs_rehash(hash_clave)


def verificar_clave_ficticia(clave: str) -> None:
    """Igualar el tiempo de respuesta cuando el correo no existe (evita enumeracion por temporizacion)."""
    global _hash_ficticio
    if _hash_ficticio is None:
        _hash_ficticio = _hasher.hash(secrets.token_urlsafe(16))
    verificar_clave(_hash_ficticio, clave)


def crear_jwt(sub: uuid.UUID, rol: str, tipo: str, minutos: int, extra: dict[str, Any] | None = None) -> str:
    cfg = obtener_configuracion()
    ts = ahora()
    carga: dict[str, Any] = {
        "sub": str(sub),
        "rol": rol,
        "tipo": tipo,
        "jti": uuid.uuid4().hex,
        "iss": cfg.jwt_emisor,
        "iat": ts,
        "exp": ts + timedelta(minutes=minutos),
    }
    if extra:
        carga.update(extra)
    return jwt.encode(carga, cfg.jwt_secreto, algorithm="HS256")


def decodificar_jwt(token: str, tipo_esperado: str) -> dict[str, Any]:
    cfg = obtener_configuracion()
    try:
        carga: dict[str, Any] = jwt.decode(
            token,
            cfg.jwt_secreto,
            algorithms=["HS256"],
            issuer=cfg.jwt_emisor,
            options={"require": ["exp", "iat", "sub", "jti", "iss"]},
        )
    except jwt.ExpiredSignatureError:
        raise ErrorNegocio("TOKEN_EXPIRADO", "El token expiro.", 401) from None
    except jwt.PyJWTError:
        raise ErrorNegocio("TOKEN_INVALIDO", "Token invalido.", 401) from None
    if carga.get("tipo") != tipo_esperado:
        raise ErrorNegocio("TOKEN_INVALIDO", "Token invalido.", 401)
    return carga


def generar_token_opaco() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def sha256_hex(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def hmac_codigo(codigo: str) -> str:
    """HMAC-SHA256 con clave derivada de la clave de cifrado. Los codigos de recuperacion tienen 80 bits de entropia."""
    clave = hmac.new(obtener_configuracion().clave_cifrado_bytes, b"codigo-recuperacion-mfa-v1", "sha256").digest()
    return hmac.new(clave, codigo.encode(), "sha256").hexdigest()
