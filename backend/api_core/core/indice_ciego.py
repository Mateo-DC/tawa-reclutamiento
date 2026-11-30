"""Indice ciego (HMAC-SHA256) para datos personales cifrados: permite unicidad y busqueda EXACTA sin descifrar (RNF-04).

Un DNI tiene solo 8 digitos: sin clave, su hash seria reversible por fuerza bruta. Por eso la clave del indice es
secreta, distinta de la de cifrado y se custodia aparte (rotarla exige recalcular todos los indices).
"""

import hmac

from api_core.core.config import obtener_configuracion


def indice(dominio: str, valor: str) -> str:
    """`dominio` separa espacios de valores (un DNI y un correo nunca colisionan)."""
    return hmac.new(obtener_configuracion().clave_indice_bytes, f"{dominio}\x00{valor}".encode(), "sha256").hexdigest()
