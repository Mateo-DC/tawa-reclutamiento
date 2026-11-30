"""Validacion y normalizacion de cada fila importada. Los mensajes NUNCA incluyen valores de la fila (pueden ser datos
personales): solo el numero de fila y el nombre de la columna."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from email_validator import EmailNotValidError, validate_email

from api_core.core.validaciones import normalizar_dni
from api_core.postulaciones.formatos import EXTRAS

_TELEFONO = re.compile(r"^\+?\d{6,15}$")
_FORMATOS_FECHA = ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S")


@dataclass
class FilaImportable:
    fila: int
    dni: str
    nombre: str
    correo: str | None = None
    telefono: str | None = None
    fecha: datetime | None = None
    extras: dict[str, str] = field(default_factory=dict)


@dataclass
class ResultadoFila:
    fila: int
    datos: FilaImportable | None
    errores: list[tuple[str, str]]  # (codigo, mensaje)
    advertencias: list[str]  # codigos


def _fecha(texto: str) -> datetime | None:
    texto = texto.strip()
    candidatos = [lambda t: datetime.fromisoformat(t)] + [
        (lambda t, f=f: datetime.strptime(t, f))
        for f in _FORMATOS_FECHA  # noqa: DTZ007
    ]
    for intento in candidatos:
        try:
            d = intento(texto)
        except ValueError:
            continue
        d = d if d.tzinfo else d.replace(tzinfo=UTC)
        return d if d <= datetime.now(UTC) + timedelta(days=1) else None  # fechas futuras: dato dudoso
    return None


def validar_fila(fila: int, valores: dict[str, str], mapa: dict[str, str]) -> ResultadoFila:
    def val(canon: str) -> str:
        return valores.get(mapa[canon], "").strip() if canon in mapa else ""

    errores: list[tuple[str, str]] = []
    advertencias: list[str] = []

    dni = normalizar_dni(val("dni"))
    if dni is None:
        errores.append(("DNI_INVALIDO", f"Fila {fila}: la columna DNI no tiene un DNI valido (8 digitos)."))

    if "nombre_completo" in mapa:
        nombre = val("nombre_completo")
    else:
        nombre = f"{val('nombres')} {val('apellidos')}"
    nombre = " ".join(nombre.split())
    if len(nombre) < 2 or len(nombre) > 200 or nombre.replace(" ", "").isdigit():
        errores.append(("NOMBRE_INVALIDO", f"Fila {fila}: el nombre esta vacio o no es valido."))

    if errores:
        return ResultadoFila(fila, None, errores, advertencias)

    correo: str | None = None
    if val("correo"):
        try:
            correo = validate_email(val("correo"), check_deliverability=False).normalized.lower()
            if len(correo) > 254:
                raise EmailNotValidError("largo")
        except EmailNotValidError:
            advertencias.append("CORREO_INVALIDO_OMITIDO")

    telefono: str | None = None
    if val("telefono"):
        limpio = re.sub(r"[\s\-().]", "", val("telefono"))
        if _TELEFONO.match(limpio):
            telefono = limpio
        else:
            advertencias.append("TELEFONO_INVALIDO_OMITIDO")

    fecha: datetime | None = None
    if val("fecha_postulacion"):
        fecha = _fecha(val("fecha_postulacion"))
        if fecha is None:
            advertencias.append("FECHA_INVALIDA_OMITIDA")

    extras = {k: v[:200] for k in EXTRAS if k in mapa and (v := val(k))}
    assert dni is not None  # noqa: S101 (garantizado: sin DNI valido ya se retorno con error)
    return ResultadoFila(fila, FilaImportable(fila, dni, nombre, correo, telefono, fecha, extras), [], advertencias)
