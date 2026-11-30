"""Reconocimiento de columnas de los archivos de postulaciones.

SUPUESTO (pendiente de confirmar con exports reales de Bumeran/Computrabajo): los encabezados se normalizan
(minusculas, sin tildes, espacios -> '_') y se reconocen por sinonimos. Cuando se disponga de un export real,
los ajustes especificos de cada portal van en ALIAS_POR_PORTAL sin tocar el resto del codigo.
"""

import re
import unicodedata

ALIAS: dict[str, frozenset[str]] = {
    "dni": frozenset(
        {
            "dni",
            "documento",
            "documento_de_identidad",
            "nro_documento",
            "numero_documento",
            "n_documento",
            "num_documento",
            "doc_identidad",
        }
    ),
    "nombre_completo": frozenset(
        {
            "nombre_completo",
            "nombre",
            "nombres_y_apellidos",
            "nombre_y_apellido",
            "nombre_y_apellidos",
            "apellidos_y_nombres",
            "candidato",
        }
    ),
    "nombres": frozenset({"nombres", "primer_nombre"}),
    "apellidos": frozenset({"apellidos", "apellido"}),
    "correo": frozenset({"correo", "email", "e_mail", "correo_electronico", "mail"}),
    "telefono": frozenset({"telefono", "celular", "movil", "telefono_celular", "telefono_movil", "nro_celular"}),
    "fecha_postulacion": frozenset(
        {"fecha_postulacion", "fecha_de_postulacion", "fecha", "fecha_aplicacion", "fecha_de_aplicacion"}
    ),
}
# Unicas columnas NO personales que se conservan en payload_origen. Todo lo demas se descarta (minimizacion de datos).
EXTRAS: dict[str, frozenset[str]] = {
    "cargo_postulado": frozenset({"cargo_postulado", "puesto", "puesto_postulado", "cargo"}),
    "ciudad": frozenset({"ciudad", "ubicacion", "distrito"}),
    "expectativa_salarial": frozenset(
        {"expectativa_salarial", "pretension_salarial", "pretension", "salario_pretendido"}
    ),
    "educacion": frozenset({"educacion", "nivel_educativo", "grado_academico"}),
    "experiencia_anios": frozenset(
        {"experiencia_anios", "anios_de_experiencia", "anos_de_experiencia", "anos_experiencia", "experiencia"}
    ),
}
ALIAS_POR_PORTAL: dict[str, dict[str, frozenset[str]]] = {}


def normalizar_encabezado(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", sin_tildes.lower()).strip("_")


class ColumnasFaltantesError(Exception):
    def __init__(self, faltantes: list[str]):
        super().__init__("columnas obligatorias ausentes")
        self.faltantes = faltantes


def mapear(encabezados: list[str], portal: str) -> tuple[dict[str, str], list[str]]:
    """Devuelve ({campo_canonico: encabezado_normalizado}, [encabezados ignorados])."""
    extra_portal = ALIAS_POR_PORTAL.get(portal, {})
    mapa: dict[str, str] = {}
    usados: set[str] = set()
    for tabla in (ALIAS, EXTRAS):
        for canon, sinonimos in tabla.items():
            todos = sinonimos | extra_portal.get(canon, frozenset())
            for h in encabezados:
                if h in todos and canon not in mapa and h not in usados:
                    mapa[canon] = h
                    usados.add(h)
    faltantes = []
    if "dni" not in mapa:
        faltantes.append("dni")
    if "nombre_completo" not in mapa and not ("nombres" in mapa and "apellidos" in mapa):
        faltantes.append("nombre_completo (o nombres + apellidos)")
    if faltantes:
        raise ColumnasFaltantesError(faltantes)
    return mapa, [h for h in encabezados if h not in usados]
