"""Modelo de auditoria de SOLO INSERCION (RNF-04).

La inmutabilidad se aplica en la base de datos (ver migracion 0001):
  1) el rol de la aplicacion solo tiene INSERT y SELECT sobre la tabla;
  2) un trigger rechaza UPDATE, DELETE y TRUNCATE para cualquier rol.
Nunca se guardan datos personales en claro: solo identificadores y acciones.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, String, func
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from api_core.core.db import Base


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
    detalle: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
