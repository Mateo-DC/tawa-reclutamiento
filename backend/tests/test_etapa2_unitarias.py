"""Pruebas unitarias (sin BD) de la Etapa 2: validadores, estados, cursores, indice ciego y validacion de filas."""

import itertools
import types
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from api_core.clientes.esquemas import ClienteActualizar, ClienteCrear
from api_core.core.config import Configuracion, obtener_configuracion
from api_core.core.errores import ErrorNegocio
from api_core.core.indice_ciego import indice
from api_core.core.paginacion import codificar_cursor, decodificar_cursor
from api_core.core.validaciones import digito_verificador_ruc, normalizar_dni, ruc_valido
from api_core.postulaciones.formatos import ColumnasFaltantesError, mapear, normalizar_encabezado
from api_core.postulaciones.validacion import validar_fila
from api_core.vacantes import estados
from api_core.vacantes.esquemas import VacanteActualizar, VacanteCrear

# ------------------------------------------------------------------ RUC y DNI


@pytest.mark.parametrize("ruc", ["20100070970", "20131312955", "10123456781"])
def test_ruc_validos(ruc):
    assert ruc_valido(ruc)


@pytest.mark.parametrize(
    "ruc", ["20100070971", "2010007097", "201000709700", "30100070970", "abcdefghijk", "", "20100070 70"]
)
def test_ruc_invalidos(ruc):
    assert not ruc_valido(ruc)


def test_generador_de_ruc_sinteticos_es_coherente():
    for n in range(200):
        base = f"2011{n:06d}"
        assert ruc_valido(base + digito_verificador_ruc(base))


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("12345678", "12345678"),
        ("1234567", "01234567"),
        ("123456", "00123456"),
        (" 123 456 78 ", "12345678"),
        ("12345678.0", "12345678"),
        ("12-345-678", "12345678"),
        ("12345", None),
        ("123456789", None),
        ("", None),
        ("ABC12345", None),
        ("١٢٣٤٥٦٧٨", None),
        ("1234567a", None),
    ],
)
def test_normalizar_dni(entrada, esperado):
    assert normalizar_dni(entrada) == esperado


# ------------------------------------------------------------------ maquina de estados (exhaustiva)

PERMITIDAS = {
    ("borrador", "publicada"),
    ("borrador", "cerrada"),
    ("publicada", "borrador"),
    ("publicada", "en_proceso"),
    ("publicada", "cerrada"),
    ("en_proceso", "cerrada"),
}


@pytest.mark.parametrize(
    ("a", "b"), list(itertools.product(("borrador", "publicada", "en_proceso", "cerrada"), repeat=2))
)
def test_matriz_completa_de_transiciones(a, b):
    assert estados.puede_transicionar(a, b) == ((a, b) in PERMITIDAS)


def test_propiedades_de_la_maquina():
    assert not estados.TRANSICIONES["cerrada"]  # terminal
    assert "cerrada" not in estados.EDITABLES
    assert not estados.puede_transicionar("desconocido", "publicada")
    assert not estados.puede_transicionar("en_proceso", "borrador")  # no se "des-inicia" un proceso


def _v(**kw):
    base = {"cargo": "Analista", "descripcion": "x" * 40, "ubicacion": "Lima"}
    return types.SimpleNamespace(**{**base, **kw})


def test_campos_faltantes_para_publicar():
    assert estados.campos_faltantes_para_publicar(_v()) == []
    assert estados.campos_faltantes_para_publicar(_v(descripcion=None, ubicacion=" ")) == ["descripcion", "ubicacion"]
    assert estados.campos_faltantes_para_publicar(_v(descripcion="corta")) == ["descripcion"]
    assert estados.campos_faltantes_para_publicar(_v(cargo="  ")) == ["cargo"]


# ------------------------------------------------------------------ esquemas


def test_cliente_crear_valida_ruc_y_rechaza_extras():
    assert ClienteCrear(razon_social="Acme SAC", ruc="20100070970").ruc == "20100070970"
    with pytest.raises(ValidationError):
        ClienteCrear(razon_social="Acme SAC", ruc="20100070971")
    with pytest.raises(ValidationError):
        ClienteCrear(razon_social="Acme SAC", ruc="20100070970", activo=True)  # campo desconocido
    with pytest.raises(ValidationError):
        ClienteActualizar()  # sin cambios


def test_vacante_esquemas():
    import uuid

    assert VacanteCrear(id_cliente=uuid.uuid4(), cargo="Analista").numero_posiciones == 1
    for malo in ({"numero_posiciones": 0}, {"numero_posiciones": 501}, {"cargo": "ab"}):
        with pytest.raises(ValidationError):
            VacanteCrear(**{"id_cliente": uuid.uuid4(), "cargo": "Analista", **malo})
    with pytest.raises(ValidationError):
        VacanteActualizar(version=1)  # solo version: nada que cambiar
    with pytest.raises(ValidationError):
        VacanteActualizar(version=0, cargo="Analista")
    assert VacanteActualizar(version=2, ubicacion="Cusco").model_fields_set == {"version", "ubicacion"}


# ------------------------------------------------------------------ cursores


def test_cursor_ida_y_vuelta_y_manipulacion():
    c = codificar_cursor({"f": "2026-01-01T00:00:00+00:00", "i": "abc"})
    assert decodificar_cursor(c, {"f", "i"}) == {"f": "2026-01-01T00:00:00+00:00", "i": "abc"}
    for malo in ("!!!", "", codificar_cursor({"f": 1}), codificar_cursor({"f": 1, "i": 2, "x": 3}), "e30"):
        with pytest.raises(ErrorNegocio) as e:
            decodificar_cursor(malo, {"f", "i"})
        assert e.value.codigo == "CURSOR_INVALIDO" and e.value.estado == 422


# ------------------------------------------------------------------ indice ciego y claves


def test_indice_ciego_determinista_y_separado_por_dominio():
    assert indice("dni", "12345678") == indice("dni", "12345678")
    assert indice("dni", "12345678") != indice("correo", "12345678")
    assert indice("dni", "12345678") != indice("dni", "12345679")
    assert len(indice("dni", "x")) == 64 and "12345678" not in indice("dni", "12345678")


def test_indice_depende_de_la_clave(monkeypatch):
    antes = indice("dni", "12345678")
    monkeypatch.setenv("TAWA_CLAVE_INDICE", "QUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUE=")
    obtener_configuracion.cache_clear()
    try:
        assert indice("dni", "12345678") != antes
    finally:
        monkeypatch.undo()
        obtener_configuracion.cache_clear()


def test_clave_de_indice_debe_ser_distinta_y_valida(monkeypatch):
    monkeypatch.setenv("TAWA_CLAVE_INDICE", obtener_configuracion().clave_cifrado)
    with pytest.raises(ValidationError, match="distinta"):
        Configuracion()
    monkeypatch.setenv("TAWA_CLAVE_INDICE", "no-es-base64-de-32-bytes")
    with pytest.raises(ValidationError):
        Configuracion()


# ------------------------------------------------------------------ columnas


def test_normalizar_encabezado():
    assert normalizar_encabezado("  Número de Documento  ") == "numero_de_documento"
    assert normalizar_encabezado("E-mail") == "e_mail"
    assert normalizar_encabezado("Años de experiencia") == "anos_de_experiencia"


def test_mapear_sinonimos_extras_e_ignoradas():
    mapa, ignoradas = mapear(
        ["documento", "nombres_y_apellidos", "email", "celular", "ciudad", "observaciones"], "Bumeran"
    )
    assert mapa == {
        "dni": "documento",
        "nombre_completo": "nombres_y_apellidos",
        "correo": "email",
        "telefono": "celular",
        "ciudad": "ciudad",
    }
    assert ignoradas == ["observaciones"]  # no reconocida: no se guardara


def test_encabezado_con_enie_se_reconoce_como_extra():
    mapa, _ = mapear([normalizar_encabezado(h) for h in ("DNI", "Nombre", "Años de experiencia")], "X")
    assert mapa["experiencia_anios"] == "anos_de_experiencia"


def test_mapear_nombres_y_apellidos_por_separado_y_faltantes():
    mapa, _ = mapear(["dni", "nombres", "apellidos"], "X")
    assert "nombres" in mapa and "apellidos" in mapa
    with pytest.raises(ColumnasFaltantesError) as e:
        mapear(["correo", "telefono"], "X")
    assert e.value.faltantes == ["dni", "nombre_completo (o nombres + apellidos)"]
    with pytest.raises(ColumnasFaltantesError) as e:
        mapear(["dni", "nombres"], "X")  # nombres sin apellidos no basta
    assert e.value.faltantes == ["nombre_completo (o nombres + apellidos)"]


# ------------------------------------------------------------------ validacion de filas

MAPA = {
    "dni": "dni",
    "nombre_completo": "nombre",
    "correo": "correo",
    "telefono": "telefono",
    "fecha_postulacion": "fecha",
    "ciudad": "ciudad",
}


def test_fila_valida_se_normaliza():
    r = validar_fila(
        2,
        {
            "dni": "1234567",
            "nombre": "  Ana   María  Pérez ",
            "correo": "ANA@Correo.COM",
            "telefono": "+51 999-888-777",
            "fecha": "15/01/2026",
            "ciudad": "Lima",
            "otra": "no",
        },
        MAPA,
    )
    d = r.datos
    assert d is not None and not r.errores and not r.advertencias
    assert (d.dni, d.nombre, d.correo, d.telefono) == ("01234567", "Ana María Pérez", "ana@correo.com", "+51999888777")
    assert d.fecha == datetime(2026, 1, 15, tzinfo=UTC)
    assert d.extras == {"ciudad": "Lima"}  # solo columnas de la lista blanca


def test_errores_de_fila_no_filtran_valores():
    r = validar_fila(
        7, {"dni": "SECRETO99", "nombre": "1234", "correo": "", "telefono": "", "fecha": "", "ciudad": ""}, MAPA
    )
    assert r.datos is None and {c for c, _ in r.errores} == {"DNI_INVALIDO", "NOMBRE_INVALIDO"}
    assert all("SECRETO99" not in m and "1234" not in m and "Fila 7" in m for _, m in r.errores)


@pytest.mark.parametrize(
    ("campo", "valor", "advertencia"),
    [
        ("correo", "no-es-correo", "CORREO_INVALIDO_OMITIDO"),
        ("telefono", "abc", "TELEFONO_INVALIDO_OMITIDO"),
        ("fecha", "manana", "FECHA_INVALIDA_OMITIDA"),
        ("fecha", "2099-01-01", "FECHA_INVALIDA_OMITIDA"),
    ],
)
def test_datos_opcionales_invalidos_se_omiten_con_advertencia(campo, valor, advertencia):
    base = {"dni": "12345678", "nombre": "Ana Perez", "correo": "", "telefono": "", "fecha": "", "ciudad": ""}
    r = validar_fila(2, {**base, campo: valor}, MAPA)
    assert r.datos is not None and r.advertencias == [advertencia]
    destino = {"correo": r.datos.correo, "telefono": r.datos.telefono, "fecha": r.datos.fecha}[campo]
    assert destino is None


def test_nombre_y_apellidos_separados():
    mapa = {"dni": "dni", "nombres": "nombres", "apellidos": "apellidos"}
    r = validar_fila(2, {"dni": "12345678", "nombres": "Ana", "apellidos": "Perez Soto"}, mapa)
    assert r.datos is not None and r.datos.nombre == "Ana Perez Soto"
