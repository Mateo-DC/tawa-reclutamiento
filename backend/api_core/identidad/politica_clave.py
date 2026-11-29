"""Politica de contrasenas segun NIST SP 800-63B: longitud, sin reglas de composicion, lista de prohibidas.

Limite conocido: la lista incluida es pequena (claves tipicas de 12+ caracteres y terminos del dominio). Para
ampliarla, configure TAWA_CLAVES_PROHIBIDAS_ARCHIVO con un archivo (una clave por linea), p. ej. extraido de una
lista publica de claves filtradas. No se consulta ningun servicio externo (la red del servicio es interna).
"""

import unicodedata
from functools import lru_cache
from pathlib import Path

from api_core.core.config import obtener_configuracion

MIN_LONGITUD = 12
MAX_LONGITUD = 128

_BASE = {
    "password1234",
    "password12345",
    "contrasena123",
    "contrasena1234",
    "123456789012",
    "1234567890123",
    "qwertyuiop12",
    "qwertyuiop123",
    "qwerty123456",
    "abcdef123456",
    "admin1234567",
    "administrador",
    "administrator",
    "iloveyou1234",
    "letmein12345",
    "welcome12345",
    "bienvenido123",
    "peru123456789",
    "tawaconsulting",
    "tawa12345678",
    "reclutamiento",
    "workin123456",
    "changeme1234",
    "cambiame12345",
    "000000000000",
    "111111111111",
    "aaaaaaaaaaaa",
    "passwordpassword",
    "123456123456",
}


def _normalizar(c: str) -> str:
    return unicodedata.normalize("NFKC", c).casefold()


@lru_cache
def _prohibidas() -> frozenset[str]:
    extra: set[str] = set()
    ruta = obtener_configuracion().claves_prohibidas_archivo
    if ruta:
        extra = {_normalizar(x.strip()) for x in Path(ruta).read_text(encoding="utf-8").splitlines() if x.strip()}
    return frozenset({_normalizar(x) for x in _BASE} | extra)


def validar_clave(clave: str, correo: str | None = None) -> list[str]:
    """Devuelve la lista de problemas (vacia si la clave es aceptable)."""
    problemas: list[str] = []
    n = len(clave)
    if n < MIN_LONGITUD:
        problemas.append(f"Debe tener al menos {MIN_LONGITUD} caracteres.")
    if n > MAX_LONGITUD:
        problemas.append(f"No puede superar {MAX_LONGITUD} caracteres.")
    norm = _normalizar(clave)
    if norm in _prohibidas() or len(set(norm)) <= 2:
        problemas.append("Es demasiado comun o predecible.")
    if correo:
        local = _normalizar(correo.split("@", 1)[0])
        if len(local) >= 4 and local in norm:
            problemas.append("No debe contener su correo.")
    if "tawa" in norm:
        problemas.append("No debe contener el nombre de la organizacion.")
    return problemas
