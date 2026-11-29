"""Cifrado a nivel de aplicacion AES-256-GCM (RNF-04). Formato: nonce(12) || texto_cifrado+etiqueta.

El dato queda ligado a su propietario mediante datos asociados (AAD): un secreto copiado a otra fila no descifra.
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from api_core.core.config import obtener_configuracion

_NONCE = 12


class ErrorDescifrado(Exception):  # noqa: N818 - nombre de dominio deliberado
    """Dato alterado, AAD distinto o clave incorrecta."""


def cifrar(texto: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(_NONCE)
    return nonce + AESGCM(obtener_configuracion().clave_cifrado_bytes).encrypt(nonce, texto, aad)


def descifrar(blob: bytes, aad: bytes) -> bytes:
    if len(blob) <= _NONCE:
        raise ErrorDescifrado("blob demasiado corto")
    try:
        return AESGCM(obtener_configuracion().clave_cifrado_bytes).decrypt(blob[:_NONCE], blob[_NONCE:], aad)
    except InvalidTag:
        raise ErrorDescifrado("autenticacion fallida") from None
