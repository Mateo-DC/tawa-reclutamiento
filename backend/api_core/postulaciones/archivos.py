"""Lectura SEGURA de archivos CSV/XLSX de postulaciones (archivo no confiable).

Defensas: limite de tamano y de filas/columnas, verificacion del contenido real (no solo la extension), proteccion
contra zip-bombs, rechazo de macros, formulas NO evaluadas (data_only) y XML endurecido (defusedxml instalado).
"""

import csv
import datetime as dt
import io
import zipfile
from pathlib import Path
from typing import Any, NamedTuple

from openpyxl import load_workbook

from api_core.core.errores import ErrorNegocio
from api_core.postulaciones.formatos import normalizar_encabezado

MAX_BYTES = 5 * 1024 * 1024
MAX_FILAS = 5000
MAX_FILAS_ESCANEADAS = MAX_FILAS * 4  # hojas con filas vacias "formateadas" no deben agotar la CPU
MAX_COLUMNAS = 40
MAX_DESCOMPRIMIDO = 50 * 1024 * 1024
MAX_ENTRADAS_ZIP = 200
MAX_CELDA = 2000


class ArchivoTabular(NamedTuple):
    encabezados: list[str]  # normalizados
    filas: list[tuple[int, dict[str, str]]]  # (numero de fila en el archivo, valores)


def _err(codigo: str, mensaje: str, estado: int = 422, detalle: Any = None) -> ErrorNegocio:
    return ErrorNegocio(codigo, mensaje, estado, detalle)


def _texto(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, dt.datetime | dt.date):
        return v.isoformat()
    return str(v).strip()[:MAX_CELDA]


def _construir(filas_crudas: Any) -> ArchivoTabular:
    """`filas_crudas`: iterable de (numero_fila, lista_de_celdas). La primera no vacia son los encabezados."""
    encabezados: list[str] = []
    indices: list[int] = []
    datos: list[tuple[int, dict[str, str]]] = []
    escaneadas = 0
    for n, celdas in filas_crudas:
        escaneadas += 1
        if escaneadas > MAX_FILAS_ESCANEADAS:
            raise _err("FILAS_EXCEDIDAS", f"El archivo supera el maximo de {MAX_FILAS} filas.", 413)
        textos = [_texto(c) for c in celdas]
        if not any(textos):
            continue
        if not encabezados:
            normalizados = [normalizar_encabezado(t) for t in textos]
            indices = [i for i, h in enumerate(normalizados) if h]
            encabezados = [normalizados[i] for i in indices]
            if len(encabezados) != len(set(encabezados)):
                raise _err("ENCABEZADOS_DUPLICADOS", "Hay columnas con el mismo encabezado.")
            if len(encabezados) > MAX_COLUMNAS:
                raise _err("COLUMNAS_EXCEDIDAS", f"El archivo supera el maximo de {MAX_COLUMNAS} columnas.", 413)
            continue
        if len(datos) >= MAX_FILAS:
            raise _err("FILAS_EXCEDIDAS", f"El archivo supera el maximo de {MAX_FILAS} filas.", 413)
        datos.append((n, {encabezados[k]: (textos[i] if i < len(textos) else "") for k, i in enumerate(indices)}))
    if not encabezados:
        raise _err("ARCHIVO_VACIO", "El archivo no contiene encabezados ni datos.")
    return ArchivoTabular(encabezados, datos)


def _leer_csv(contenido: bytes) -> ArchivoTabular:
    if contenido[:4] == b"PK\x03\x04" or b"\x00" in contenido[:4096]:
        raise _err("CONTENIDO_NO_COINCIDE", "El contenido no es un CSV de texto.", 415)
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("cp1252", errors="replace")  # exports tipicos de Excel en Windows
    primera = texto.split("\n", 1)[0]
    delimitador = max((",", ";", "\t"), key=primera.count) if any(d in primera for d in ",;\t") else ","
    try:
        lector = csv.reader(io.StringIO(texto, newline=""), delimiter=delimitador)
        return _construir((i, fila) for i, fila in enumerate(lector, start=1))
    except csv.Error:
        raise _err("ARCHIVO_ILEGIBLE", "No se pudo interpretar el CSV.") from None


def _verificar_zip(contenido: bytes) -> None:
    if contenido[:4] != b"PK\x03\x04":
        raise _err("CONTENIDO_NO_COINCIDE", "El contenido no es un archivo .xlsx valido.", 415)
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            entradas = z.infolist()
            nombres = {e.filename for e in entradas}
            if len(entradas) > MAX_ENTRADAS_ZIP or sum(e.file_size for e in entradas) > MAX_DESCOMPRIMIDO:
                raise _err("ARCHIVO_PELIGROSO", "El archivo comprimido excede los limites permitidos.", 413)
            if "xl/workbook.xml" not in nombres:
                raise _err("CONTENIDO_NO_COINCIDE", "El contenido no es un archivo .xlsx valido.", 415)
            if any(n.lower().endswith("vbaproject.bin") for n in nombres):
                raise _err("MACROS_NO_PERMITIDAS", "No se aceptan libros con macros.", 415)
    except zipfile.BadZipFile:
        raise _err("ARCHIVO_ILEGIBLE", "El archivo .xlsx esta danado.") from None


def _leer_xlsx(contenido: bytes) -> ArchivoTabular:
    _verificar_zip(contenido)
    try:
        libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)  # data_only: no evalua formulas
        try:
            hoja = libro.worksheets[0]
            return _construir((i, list(fila)) for i, fila in enumerate(hoja.iter_rows(values_only=True), start=1))
        finally:
            libro.close()
    except ErrorNegocio:
        raise
    except Exception:  # openpyxl lanza tipos muy variados ante archivos malformados
        raise _err("ARCHIVO_ILEGIBLE", "No se pudo leer el libro de Excel.") from None


def leer(nombre: str, contenido: bytes) -> ArchivoTabular:
    ext = Path(nombre or "").suffix.lower()
    if ext == ".csv":
        return _leer_csv(contenido)
    if ext == ".xlsx":
        return _leer_xlsx(contenido)
    if ext == ".xls":
        raise _err(
            "FORMATO_NO_SOPORTADO", "El formato .xls antiguo no se admite: guarde el archivo como .xlsx o .csv.", 415
        )
    raise _err("FORMATO_NO_SOPORTADO", "Solo se admiten archivos .csv o .xlsx.", 415)
