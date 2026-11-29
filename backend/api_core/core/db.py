"""SQLAlchemy 2 asincrono. El motor se crea de forma perezosa para facilitar las pruebas."""

from collections.abc import AsyncGenerator

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from api_core.core.config import obtener_configuracion

CONVENCION_NOMBRES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)


_motor: AsyncEngine | None = None
_fabrica: async_sessionmaker[AsyncSession] | None = None


def obtener_motor() -> AsyncEngine:
    global _motor, _fabrica
    if _motor is None:
        cfg = obtener_configuracion()
        _motor = create_async_engine(
            cfg.base_datos_url,
            pool_size=cfg.bd_pool_tamano,
            max_overflow=cfg.bd_pool_desborde,
            pool_pre_ping=True,
        )
        _fabrica = async_sessionmaker(_motor, expire_on_commit=False)
    return _motor


async def obtener_sesion() -> AsyncGenerator[AsyncSession]:
    obtener_motor()
    if _fabrica is None:  # pragma: no cover - obtener_motor() siempre la inicializa
        raise RuntimeError("Fabrica de sesiones no inicializada")
    async with _fabrica() as sesion:
        yield sesion


async def cerrar_motor() -> None:
    global _motor, _fabrica
    if _motor is not None:
        await _motor.dispose()
    _motor = None
    _fabrica = None
