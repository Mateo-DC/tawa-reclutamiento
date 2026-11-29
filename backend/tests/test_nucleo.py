import json
import logging

import pytest
from fastapi import APIRouter
from pydantic import BaseModel, ValidationError

from api_core.core.config import Configuracion
from api_core.core.errores import ErrorNegocio
from api_core.core.logging import FormatoJson, correlacion_id
from api_core.main import app

_r = APIRouter()


class _Entrada(BaseModel):
    dni: str


@_r.post("/_t/validacion")
async def _validacion(e: _Entrada):  # pragma: no cover - ruta de prueba
    return e


@_r.get("/_t/negocio")
async def _negocio():
    raise ErrorNegocio("CODIGO_X", "Mensaje X", 409, {"k": 1})


@_r.get("/_t/boom")
async def _boom():
    raise RuntimeError("secreto interno")


app.include_router(_r)


async def test_error_404_formato_uniforme(cliente):
    r = await cliente.get("/api/v1/no-existe")
    assert r.status_code == 404
    assert set(r.json()) == {"codigo", "mensaje", "detalle"}
    assert r.json()["codigo"] == "NO_ENCONTRADO"


async def test_error_validacion_no_devuelve_valor_recibido(cliente):
    r = await cliente.post("/_t/validacion", json={"dni": 12345678, "extra": 1})
    assert r.status_code == 422
    assert r.json()["codigo"] == "VALIDACION_FALLIDA"
    assert "12345678" not in r.text


async def test_error_negocio(cliente):
    r = await cliente.get("/_t/negocio")
    assert r.status_code == 409
    assert r.json() == {"codigo": "CODIGO_X", "mensaje": "Mensaje X", "detalle": {"k": 1}}


async def test_error_interno_no_filtra_detalles():
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://p") as c:
        r = await c.get("/_t/boom")
    assert r.status_code == 500
    assert r.json()["codigo"] == "ERROR_INTERNO"
    assert "secreto" not in r.text


async def test_correlacion_se_propaga_y_se_genera(cliente):
    r = await cliente.get("/api/v1/no-existe", headers={"X-Correlation-ID": "abc-12345678"})
    assert r.headers["X-Correlation-ID"] == "abc-12345678"
    r2 = await cliente.get("/api/v1/no-existe", headers={"X-Correlation-ID": "<script>"})
    assert r2.headers["X-Correlation-ID"] != "<script>"
    assert len(r2.headers["X-Correlation-ID"]) == 32


async def test_metricas_expuestas(cliente):
    await cliente.get("/api/v1/no-existe")
    r = await cliente.get("/metrics")
    assert r.status_code == 200
    assert "http_solicitudes_total" in r.text
    assert "http_latencia_segundos_bucket" in r.text


async def test_openapi_es_3_1_y_documenta_salud(cliente):
    r = await cliente.get("/api/v1/openapi.json")
    cuerpo = r.json()
    assert cuerpo["openapi"].startswith("3.1")
    assert "/api/v1/salud" in cuerpo["paths"]


def test_log_json_con_correlacion():
    token = correlacion_id.set("cid-123")
    try:
        reg = logging.LogRecord("t", logging.INFO, __file__, 1, "hola %s", ("mundo",), None)
        reg.campo_extra = 7
        salida = json.loads(FormatoJson().format(reg))
    finally:
        correlacion_id.reset(token)
    assert salida["mensaje"] == "hola mundo"
    assert salida["correlacion_id"] == "cid-123"
    assert salida["campo_extra"] == 7


def test_configuracion_exige_base_datos(monkeypatch):
    monkeypatch.delenv("TAWA_BASE_DATOS_URL", raising=False)
    with pytest.raises(ValidationError):
        Configuracion(_env_file=None)  # type: ignore[call-arg]


def test_configuracion_cors_y_entorno(monkeypatch):
    monkeypatch.setenv("TAWA_CORS_ORIGENES", "https://a.pe, https://b.pe,")
    monkeypatch.setenv("TAWA_ENTORNO", "produccion")
    cfg = Configuracion()  # type: ignore[call-arg]
    assert cfg.lista_cors == ["https://a.pe", "https://b.pe"]
    assert cfg.es_produccion
    monkeypatch.setenv("TAWA_ENTORNO", "otro")
    with pytest.raises(ValidationError):
        Configuracion()  # type: ignore[call-arg]


class _Resultado:
    def __init__(self, valor):
        self.valor = valor

    def scalar_one(self):
        return self.valor


class _SesionTamano:
    def __init__(self, valor=None, falla=False):
        self.valor, self.falla = valor, falla

    async def execute(self, *_a, **_k):
        if self.falla:
            raise ConnectionError("bd caida")
        return _Resultado(self.valor)


async def test_metricas_de_bd_disponible_y_tamano(cliente):
    from api_core.core.db import obtener_sesion

    async def _ok():
        yield _SesionTamano(valor=123456789)

    app.dependency_overrides[obtener_sesion] = _ok
    cuerpo = (await cliente.get("/metrics")).text
    assert "bd_disponible 1.0" in cuerpo and "bd_tamano_bytes 1.23456789e+08" in cuerpo


async def test_metricas_con_bd_caida_no_rompen_el_scrape(cliente):
    from api_core.core.db import obtener_sesion

    async def _mal():
        yield _SesionTamano(falla=True)

    app.dependency_overrides[obtener_sesion] = _mal
    r = await cliente.get("/metrics")
    assert r.status_code == 200 and "bd_disponible 0.0" in r.text
