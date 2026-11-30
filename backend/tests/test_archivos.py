"""Lectura segura de CSV/XLSX (sin BD). Incluye ataques tipicos contra cargas de archivos."""

import io
import zipfile

import pytest
from openpyxl import Workbook

from api_core.core.errores import ErrorNegocio
from api_core.postulaciones import archivos


def _codigo(nombre: str, contenido: bytes) -> tuple[str, int]:
    with pytest.raises(ErrorNegocio) as e:
        archivos.leer(nombre, contenido)
    return e.value.codigo, e.value.estado


def _xlsx(filas: list[list], formula: str | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    for f in filas:
        ws.append(f)
    if formula:
        ws["Z1"] = formula
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _reescribir_zip(original: bytes, cambios: dict[str, bytes], extra: dict[str, bytes] | None = None) -> bytes:
    salida = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as zin, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            zout.writestr(item.filename, cambios.get(item.filename, zin.read(item.filename)))
        for n, c in (extra or {}).items():
            zout.writestr(n, c)
    return salida.getvalue()


# ------------------------------------------------------------------ CSV


@pytest.mark.parametrize("sep", [",", ";", "\t"])
def test_csv_detecta_delimitador(sep):
    a = archivos.leer("x.csv", f"DNI{sep}Nombre\r\n12345678{sep}Ana\r\n".encode())
    assert a.encabezados == ["dni", "nombre"] and a.filas == [(2, {"dni": "12345678", "nombre": "Ana"})]


def test_csv_bom_utf8_y_cp1252():
    assert archivos.leer("x.csv", "\ufeffdni,nombre\n1,Peña".encode()).filas[0][1]["nombre"] == "Peña"
    assert archivos.leer("x.csv", "dni,nombre\n1,Peña".encode("cp1252")).filas[0][1]["nombre"] == "Peña"


def test_csv_omite_filas_vacias_conserva_numeracion_y_campos_con_saltos():
    a = archivos.leer("x.csv", b'dni,nota\n\n1,"linea1\nlinea2"\n,,\n2,ok\n')
    assert [n for n, _ in a.filas] == [3, 5] and a.filas[0][1]["nota"] == "linea1\nlinea2"


def test_csv_fila_corta_se_rellena_y_celdas_largas_se_truncan():
    a = archivos.leer("x.csv", ("dni,nombre,correo\n1\n2," + "x" * 5000 + ",c").encode())
    assert a.filas[0][1] == {"dni": "1", "nombre": "", "correo": ""}
    assert len(a.filas[1][1]["nombre"]) == archivos.MAX_CELDA


def test_csv_rechazos():
    assert _codigo("x.csv", b"") == ("ARCHIVO_VACIO", 422)
    assert _codigo("x.csv", b"dni,DNI\n1,2") == ("ENCABEZADOS_DUPLICADOS", 422)
    assert _codigo("x.csv", ("c" + ",c".join(map(str, range(41))) + "\n1").encode()) == ("COLUMNAS_EXCEDIDAS", 413)
    assert _codigo("x.csv", b"dni\n" + b"1\n" * (archivos.MAX_FILAS + 1)) == ("FILAS_EXCEDIDAS", 413)
    assert archivos.leer("x.csv", b"dni\n" + b"1\n" * archivos.MAX_FILAS).filas[-1][0] == archivos.MAX_FILAS + 1


def test_contenido_disfrazado():
    assert _codigo("x.csv", _xlsx([["dni"], [1]]))[0] == "CONTENIDO_NO_COINCIDE"  # xlsx renombrado a csv
    assert _codigo("x.csv", b"dni\x00,x\n1,2")[0] == "CONTENIDO_NO_COINCIDE"  # binario
    assert _codigo("x.xlsx", b"dni,nombre\n1,Ana")[0] == "CONTENIDO_NO_COINCIDE"  # csv renombrado a xlsx


def test_extensiones_no_soportadas():
    assert _codigo("x.xls", b"cualquier cosa") == ("FORMATO_NO_SOPORTADO", 415)
    for nombre in ("x.exe", "x.csv.exe", "x", "", "x.xlsm", "x.json"):
        assert _codigo(nombre, b"dni\n1") == ("FORMATO_NO_SOPORTADO", 415)
    assert archivos.leer("RUTA/../Datos.CSV", b"dni\n1").encabezados == ["dni"]  # el nombre solo aporta la extension


# ------------------------------------------------------------------ XLSX


def test_xlsx_tipos_de_celda():
    import datetime as dt

    a = archivos.leer(
        "x.xlsx",
        _xlsx(
            [
                ["DNI", "Nombre", "Fecha", "Monto"],
                [12345678, "Ana", dt.datetime(2026, 1, 15), 4500.0],
                [12345679.0, "Luis", dt.date(2026, 2, 1), 10.5],
            ]
        ),
    )
    assert a.filas[0][1] == {"dni": "12345678", "nombre": "Ana", "fecha": "2026-01-15T00:00:00", "monto": "4500"}
    assert a.filas[1][1]["dni"] == "12345679" and a.filas[1][1]["monto"] == "10.5"


def test_xlsx_formulas_no_se_evaluan_ni_rompen():
    a = archivos.leer("x.xlsx", _xlsx([["dni", "nombre"], ["1", "=1+1"]], formula='=HYPERLINK("http://malo","x")'))
    assert a.filas[0][1]["nombre"] in ("", "=1+1")  # nunca un resultado calculado ni una llamada externa
    assert "z" not in a.encabezados


def test_xlsx_solo_encabezados_y_limite_de_filas():
    assert archivos.leer("x.xlsx", _xlsx([["dni", "nombre"]])).filas == []
    assert _codigo("x.xlsx", _xlsx([["dni"]] + [[i] for i in range(archivos.MAX_FILAS + 1)])) == (
        "FILAS_EXCEDIDAS",
        413,
    )


def test_xlsx_zip_bomb_rechazado_sin_descomprimir():
    base = _xlsx([["dni"], [1]])
    bomba = _reescribir_zip(base, {}, {"xl/relleno.bin": b"\x00" * (archivos.MAX_DESCOMPRIMIDO + 1024)})
    assert len(bomba) < 200_000  # comprimido es pequeno...
    assert _codigo("x.xlsx", bomba) == ("ARCHIVO_PELIGROSO", 413)  # ...pero se rechaza por el tamano descomprimido


def test_xlsx_demasiadas_entradas():
    base = _xlsx([["dni"], [1]])
    muchas = _reescribir_zip(base, {}, {f"xl/x{i}.txt": b"a" for i in range(archivos.MAX_ENTRADAS_ZIP + 1)})
    assert _codigo("x.xlsx", muchas)[0] == "ARCHIVO_PELIGROSO"


def test_xlsx_con_macros_rechazado():
    con_macro = _reescribir_zip(_xlsx([["dni"], [1]]), {}, {"xl/vbaProject.bin": b"MZ..."})
    assert _codigo("x.xlsx", con_macro) == ("MACROS_NO_PERMITIDAS", 415)


def test_xlsx_zip_sin_estructura_de_excel_y_zip_danado():
    solo_zip = io.BytesIO()
    with zipfile.ZipFile(solo_zip, "w") as z:
        z.writestr("hola.txt", "hola")
    assert _codigo("x.xlsx", solo_zip.getvalue())[0] == "CONTENIDO_NO_COINCIDE"
    assert _codigo("x.xlsx", _xlsx([["dni"], [1]])[:-40])[0] in ("ARCHIVO_ILEGIBLE", "CONTENIDO_NO_COINCIDE")


def test_xlsx_bomba_de_entidades_xml_es_rechazada():
    """Billion laughs: con defusedxml las entidades estan prohibidas y la lectura falla de forma controlada."""
    hoja = (
        b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
        b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">]><worksheet xmlns="http://schemas.openxmlformats.org/'
        b'spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>&c;</t></is></c></row>'
        b"</sheetData></worksheet>"
    )
    malo = _reescribir_zip(_xlsx([["dni"], [1]]), {"xl/worksheets/sheet1.xml": hoja})
    assert _codigo("x.xlsx", malo)[0] == "ARCHIVO_ILEGIBLE"
