"""TOTP (RFC 6238) sobre HOTP (RFC 4226), HMAC-SHA1, 6 digitos, paso de 30 s: compatible con apps autenticadoras."""

import base64
import hmac
import os
import struct
import time
from urllib.parse import quote

PASO_SEGUNDOS = 30
DIGITOS = 6


def generar_secreto() -> str:
    """160 bits en Base32 sin relleno (formato estandar de las apps)."""
    return base64.b32encode(os.urandom(20)).decode().rstrip("=")


def _hotp(secreto_b32: str, contador: int, digitos: int = DIGITOS, algoritmo: str = "sha1") -> str:
    clave = base64.b32decode(secreto_b32 + "=" * (-len(secreto_b32) % 8), casefold=True)
    mac = hmac.new(clave, struct.pack(">Q", contador), algoritmo).digest()
    desplazamiento = mac[-1] & 0x0F
    numero = struct.unpack(">I", mac[desplazamiento : desplazamiento + 4])[0] & 0x7FFFFFFF
    return str(numero % 10**digitos).zfill(digitos)


def codigo_para(secreto_b32: str, instante: float, digitos: int = DIGITOS) -> str:
    return _hotp(secreto_b32, int(instante // PASO_SEGUNDOS), digitos)


def verificar(
    secreto_b32: str, codigo: str, ahora: float | None = None, ventana: int = 1, ultimo_paso: int | None = None
) -> int | None:
    """Devuelve el paso aceptado o None. Tolera +-`ventana` pasos de desfase de reloj.

    `ultimo_paso` impide reutilizar un codigo ya aceptado (anti-repeticion): solo se aceptan pasos posteriores.
    """
    if len(codigo) != DIGITOS or not codigo.isascii() or not codigo.isdigit():
        return None
    base = int((time.time() if ahora is None else ahora) // PASO_SEGUNDOS)
    aceptado: int | None = None
    for delta in range(-ventana, ventana + 1):  # sin cortar antes: tiempo de ejecucion constante
        paso = base + delta
        coincide = hmac.compare_digest(_hotp(secreto_b32, paso), codigo)
        if coincide and (ultimo_paso is None or paso > ultimo_paso) and (aceptado is None or paso > aceptado):
            aceptado = paso
    return aceptado


def uri_aprovisionamiento(secreto_b32: str, cuenta: str, emisor: str) -> str:
    return (
        f"otpauth://totp/{quote(emisor)}:{quote(cuenta)}?secret={secreto_b32}"
        f"&issuer={quote(emisor)}&algorithm=SHA1&digits={DIGITOS}&period={PASO_SEGUNDOS}"
    )


_ALFABETO = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def generar_codigo_recuperacion() -> str:
    """16 caracteres Base32 = 80 bits, formato XXXX-XXXX-XXXX-XXXX."""
    import secrets

    c = "".join(secrets.choice(_ALFABETO) for _ in range(16))
    return "-".join(c[i : i + 4] for i in range(0, 16, 4))


def normalizar_codigo_recuperacion(texto: str) -> str | None:
    c = texto.replace("-", "").replace(" ", "").upper()
    if len(c) != 16 or any(ch not in _ALFABETO for ch in c):
        return None
    return "-".join(c[i : i + 4] for i in range(0, 16, 4))
