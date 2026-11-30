"""Maquina de estados de la vacante (PN-01). Funciones puras: se prueban sin base de datos.

borrador -> publicada -> en_proceso -> cerrada
  * publicada -> borrador   solo si NO hay postulaciones ("retirar")
  * cualquier estado no terminal -> cerrada (con motivo)
  * en_proceso lo activa automaticamente la primera postulacion recibida
  * cerrada es terminal: no admite ediciones ni transiciones
"""

from typing import Protocol

TRANSICIONES: dict[str, frozenset[str]] = {
    "borrador": frozenset({"publicada", "cerrada"}),
    "publicada": frozenset({"borrador", "en_proceso", "cerrada"}),
    "en_proceso": frozenset({"cerrada"}),
    "cerrada": frozenset(),
}
EDITABLES = frozenset({"borrador", "publicada", "en_proceso"})
MIN_DESCRIPCION = 30


class _TieneCamposPublicables(Protocol):
    cargo: str
    descripcion: str | None
    ubicacion: str | None


def puede_transicionar(origen: str, destino: str) -> bool:
    return destino in TRANSICIONES.get(origen, frozenset())


def campos_faltantes_para_publicar(v: _TieneCamposPublicables) -> list[str]:
    faltan: list[str] = []
    if not v.cargo or not v.cargo.strip():
        faltan.append("cargo")
    if not v.descripcion or len(v.descripcion.strip()) < MIN_DESCRIPCION:
        faltan.append("descripcion")
    if not v.ubicacion or not v.ubicacion.strip():
        faltan.append("ubicacion")
    return faltan
