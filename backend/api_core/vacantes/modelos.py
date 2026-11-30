"""Vacante (SV-01)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from api_core.core.db import Base

ESTADOS = ("borrador", "publicada", "en_proceso", "cerrada")


class Vacante(Base):
    __tablename__ = "vacante"
    __table_args__ = (
        CheckConstraint("estado IN ('borrador','publicada','en_proceso','cerrada')", name="estado_valido"),
        CheckConstraint("numero_posiciones >= 1", name="posiciones_positivas"),
        CheckConstraint("version >= 1", name="version_positiva"),
        # Integridad del cierre: una vacante cerrada tiene fecha y motivo; las demas no.
        CheckConstraint(
            "(estado = 'cerrada' AND fecha_cierre IS NOT NULL AND motivo_cierre IS NOT NULL)"
            " OR (estado <> 'cerrada' AND fecha_cierre IS NULL)",
            name="cierre_coherente",
        ),
        Index("ix_vacante_fecha_id", "fecha", "id_vacante"),
    )

    id_vacante: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    id_cliente: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cliente.id_cliente", ondelete="RESTRICT"), nullable=False, index=True
    )
    id_reclutador: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reclutador.id_reclutador", ondelete="RESTRICT"), nullable=False, index=True
    )
    cargo: Mapped[str] = mapped_column(String(150), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text)
    ubicacion: Mapped[str | None] = mapped_column(String(120))
    numero_posiciones: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    estado: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'borrador'"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    fecha_publicacion: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_cierre: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_cierre: Mapped[str | None] = mapped_column(String(500))
    # Concurrencia optimista: PATCH exige la version leida; evita pisar cambios de otro usuario.
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
