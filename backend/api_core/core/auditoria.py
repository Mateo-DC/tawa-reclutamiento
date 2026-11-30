"""Modelo de auditoria de SOLO INSERCION (RNF-04).

La inmutabilidad se aplica en la base de datos (ver migracion 0001):
  1) el rol de la aplicacion solo tiene INSERT y SELECT sobre la tabla;
  2) un trigger rechaza UPDATE, DELETE y TRUNCATE para cualquier rol.
Nunca se guardan datos personales en claro: solo identificadores y acciones.
"""

import ipaddress
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, String, func
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from api_core.core.db import Base
from api_core.core.logging import correlacion_id


class Auditoria(Base):
    __tablename__ = "auditoria"

    id_evento: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[Any | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuario.id_usuario", ondelete="RESTRICT"),
        index=True,
    )
    accion: Mapped[str] = mapped_column(String(80), nullable=False)
    entidad: Mapped[str] = mapped_column(String(60), nullable=False)
    id_entidad: Mapped[str | None] = mapped_column(String(64))
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    ip_origen: Mapped[str | None] = mapped_column(INET)
    correlacion_id: Mapped[str | None] = mapped_column(String(64))
    detalle: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


def _ip_valida(ip: str | None) -> str | None:
    if not ip:
        return None
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def registrar(
    sesion: AsyncSession,
    *,
    accion: str,
    entidad: str,
    id_usuario: Any | None = None,
    id_entidad: str | None = None,
    ip: str | None = None,
    detalle: dict[str, Any] | None = None,
) -> None:
    """Agrega un evento a la sesion (se persiste con el commit del llamador).

    `detalle` NUNCA debe contener datos personales (correos, DNI, nombres): solo codigos y motivos.
    """
    cid = correlacion_id.get()
    sesion.add(
        Auditoria(
            id_usuario=id_usuario,
            accion=accion,
            entidad=entidad,
            id_entidad=id_entidad,
            ip_origen=_ip_valida(ip),
            correlacion_id=None if cid == "-" else cid,
            detalle=detalle,
        )
    )
