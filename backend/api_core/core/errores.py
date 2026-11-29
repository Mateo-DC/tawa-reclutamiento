"""Formato uniforme de error {codigo, mensaje, detalle} (seccion 8.1)."""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

registro = logging.getLogger("api_core.errores")


class ErrorRespuesta(BaseModel):
    codigo: str
    mensaje: str
    detalle: Any | None = None


class ErrorNegocio(Exception):  # noqa: N818 - nombre de dominio deliberado
    """Error de dominio con codigo estable (p. ej. CREDENCIALES_INVALIDAS)."""

    def __init__(
        self, codigo: str, mensaje: str, estado: int = 400, detalle: Any | None = None
    ):
        super().__init__(mensaje)
        self.codigo, self.mensaje, self.estado, self.detalle = (
            codigo,
            mensaje,
            estado,
            detalle,
        )


_CODIGOS_HTTP = {
    400: "SOLICITUD_INVALIDA",
    401: "NO_AUTENTICADO",
    403: "ACCESO_DENEGADO",
    404: "NO_ENCONTRADO",
    405: "METODO_NO_PERMITIDO",
    409: "CONFLICTO",
    413: "CARGA_EXCESIVA",
    422: "VALIDACION_FALLIDA",
    429: "DEMASIADAS_SOLICITUDES",
}


def _respuesta(
    estado: int,
    codigo: str,
    mensaje: str,
    detalle: Any | None = None,
    cabeceras: Mapping[str, str] | None = None,
) -> JSONResponse:
    cuerpo = ErrorRespuesta(codigo=codigo, mensaje=mensaje, detalle=detalle)
    return JSONResponse(
        status_code=estado, content=cuerpo.model_dump(), headers=cabeceras
    )


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(ErrorNegocio)
    async def _negocio(_: Request, exc: ErrorNegocio) -> JSONResponse:
        return _respuesta(exc.estado, exc.codigo, exc.mensaje, exc.detalle)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        codigo = _CODIGOS_HTTP.get(exc.status_code, "ERROR_HTTP")
        return _respuesta(
            exc.status_code,
            codigo,
            str(exc.detail),
            None,
            getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Solo ubicacion y tipo: nunca se devuelve el valor recibido (puede ser dato personal).
        detalle = [
            {
                "campo": ".".join(str(p) for p in e["loc"]),
                "tipo": e["type"],
                "mensaje": e["msg"],
            }
            for e in exc.errors()
        ]
        return _respuesta(
            422, "VALIDACION_FALLIDA", "Los datos enviados no son validos.", detalle
        )

    @app.exception_handler(Exception)
    async def _inesperado(_: Request, exc: Exception) -> JSONResponse:
        registro.exception("error_no_controlado", extra={"tipo": type(exc).__name__})
        return _respuesta(500, "ERROR_INTERNO", "Ocurrio un error interno.")
