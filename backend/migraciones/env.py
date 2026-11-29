"""Entorno Alembic asincrono. Usa el rol MIGRADOR (propietario), distinto del rol de la aplicacion."""

import asyncio
import os

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from api_core.modelos import Base

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    url = os.environ.get("TAWA_BD_MIGRACION_URL") or os.environ.get(
        "TAWA_BASE_DATOS_URL"
    )
    if not url:
        raise RuntimeError("Defina TAWA_BD_MIGRACION_URL (o TAWA_BASE_DATOS_URL).")
    return url


def _ejecutar(conexion) -> None:
    context.configure(
        connection=conexion, target_metadata=target_metadata, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()


async def _en_linea() -> None:
    motor = create_async_engine(_url())
    async with motor.connect() as conexion:
        await conexion.run_sync(_ejecutar)
    await motor.dispose()


if context.is_offline_mode():
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(_en_linea())
