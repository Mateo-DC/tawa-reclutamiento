"""GET /api/v1/salud: verificacion de disponibilidad (RNF-05)."""

import asyncio
from collections.abc import AsyncIterator
from typing import Literal

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.core.config import Configuracion, obtener_configuracion
from api_core.core.db import obtener_sesion

router = APIRouter(tags=["Salud"])
TIEMPO_ESPERA = 2.0


class EstadoSalud(BaseModel):
    estado: Literal["ok", "degradado"] = Field(examples=["ok"])
    servicio: str
    version: str
    componentes: dict[str, Literal["ok", "falla"]]


async def obtener_redis(
    cfg: Configuracion = Depends(obtener_configuracion),
) -> AsyncIterator[aioredis.Redis]:
    cliente = aioredis.from_url(cfg.redis_url)
    try:
        yield cliente
    finally:
        await cliente.aclose()


@router.get(
    "/salud",
    response_model=EstadoSalud,
    summary="Estado del servicio",
    responses={
        503: {"model": EstadoSalud, "description": "Algun componente no responde"}
    },
)
async def salud(
    respuesta: Response,
    sesion: AsyncSession = Depends(obtener_sesion),
    redis: aioredis.Redis = Depends(obtener_redis),
    cfg: Configuracion = Depends(obtener_configuracion),
) -> EstadoSalud:
    async def _bd() -> None:
        await sesion.execute(text("SELECT 1"))

    async def _redis() -> None:
        await redis.ping()

    resultados = await asyncio.gather(
        asyncio.wait_for(_bd(), TIEMPO_ESPERA),
        asyncio.wait_for(_redis(), TIEMPO_ESPERA),
        return_exceptions=True,
    )
    comp: dict[str, Literal["ok", "falla"]] = {
        nombre: ("falla" if isinstance(r, BaseException) else "ok")
        for nombre, r in zip(("base_datos", "redis"), resultados, strict=True)
    }
    sano = all(v == "ok" for v in comp.values())
    if not sano:
        respuesta.status_code = 503
    return EstadoSalud(
        estado="ok" if sano else "degradado",
        servicio=cfg.nombre_servicio,
        version=cfg.version,
        componentes=comp,
    )
