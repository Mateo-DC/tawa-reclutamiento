"""Punto de entrada de api-core (SV-01, 03, 04, 05, 06, 07). Los modulos se registran por servicio."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from api_core.core.config import obtener_configuracion
from api_core.core.db import cerrar_motor
from api_core.core.errores import registrar_manejadores
from api_core.core.logging import configurar_logging
from api_core.core.middleware import MiddlewareObservabilidad
from api_core.identidad.router import router_auth, router_usuarios
from api_core.salud.router import router as router_salud

PREFIJO = "/api/v1"


@asynccontextmanager
async def ciclo_vida(_: FastAPI) -> AsyncIterator[None]:
    yield
    await cerrar_motor()


def crear_app() -> FastAPI:
    cfg = obtener_configuracion()
    configurar_logging(cfg.nivel_log)
    app = FastAPI(
        title="Portal de Gestion y Analisis de Reclutamiento - Tawa Consulting",
        version=cfg.version,
        description="API del portal complementario a Workin. Contrato OpenAPI 3.1.",
        openapi_url=f"{PREFIJO}/openapi.json",
        docs_url=f"{PREFIJO}/docs",
        redoc_url=f"{PREFIJO}/redoc",
        lifespan=ciclo_vida,
    )
    app.add_middleware(MiddlewareObservabilidad)
    if cfg.lista_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.lista_cors,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )
    registrar_manejadores(app)
    app.include_router(router_salud, prefix=PREFIJO)
    app.include_router(router_auth, prefix=PREFIJO)
    app.include_router(router_usuarios, prefix=PREFIJO)

    @app.get("/metrics", include_in_schema=False)
    async def metricas() -> Response:  # solo red interna: Nginx no lo expone
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = crear_app()
