"""Paginacion por cursor (seccion 8.1): el cursor es la posicion del ultimo elemento, codificada en base64url."""

import base64
import binascii
import json
from typing import Any

from api_core.core.errores import ErrorNegocio


def codificar_cursor(datos: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(datos, separators=(",", ":")).encode()).decode().rstrip("=")


def decodificar_cursor(cursor: str, claves: set[str]) -> dict[str, Any]:
    try:
        datos = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        datos = None
    if not isinstance(datos, dict) or set(datos) != claves:
        raise ErrorNegocio("CURSOR_INVALIDO", "El cursor de paginacion no es valido.", 422)
    return datos
