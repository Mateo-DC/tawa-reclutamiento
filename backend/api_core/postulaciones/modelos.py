"""Portal de origen, candidato y postulacion (RF-03/RF-04; la deduplicacion difusa llega en la Etapa 3)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from api_core.core.db import Base

ESTADOS_POSTULACION = ("recibida", "preseleccionada", "entrevista", "finalista", "seleccionada", "descartada")


class PortalOrigen(Base):
    __tablename__ = "portal_origen"
    __table_args__ = (CheckConstraint("tipo IN ('API','archivo')", name="tipo_valido"),)

    id_portal: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    tipo: Mapped[str] = mapped_column(String(10), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Candidato(Base):
    """DNI y correo se guardan CIFRADOS (AES-256-GCM, AAD = id del candidato) con indice ciego
    (HMAC) para unicidad y busqueda exacta."""

    __tablename__ = "candidato"
    __table_args__ = (
        Index(
            "ix_candidato_nombre_trgm",
            "nombre_completo",
            postgresql_using="gin",
            postgresql_ops={"nombre_completo": "gin_trgm_ops"},
        ),
    )

    id_candidato: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre_completo: Mapped[str] = mapped_column(String(200), nullable=False)
    dni_cifrado: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    dni_indice: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    correo_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    correo_indice: Mapped[str | None] = mapped_column(String(64), unique=True)
    telefono: Mapped[str | None] = mapped_column(String(30))
    cv_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)  # sin endpoint de descarga hasta SV-03
    cv_nombre: Mapped[str | None] = mapped_column(String(200))
    cv_tipo: Mapped[str | None] = mapped_column(String(100))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Politica de retencion (RNF-04): el plazo esta pendiente de definir; aun no hay borrado programado.
    conservar_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Postulacion(Base):
    __tablename__ = "postulacion"
    __table_args__ = (
        UniqueConstraint("id_vacante", "id_candidato", name="uq_postulacion_vacante_candidato"),
        CheckConstraint(
            "estado IN ('recibida','preseleccionada','entrevista','finalista','seleccionada','descartada')",
            name="estado_valido",
        ),
        Index("ix_postulacion_fecha_id", "fecha", "id_postulacion"),
    )

    id_postulacion: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    id_vacante: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vacante.id_vacante", ondelete="RESTRICT"), nullable=False, index=True
    )
    id_candidato: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("candidato.id_candidato", ondelete="RESTRICT"), nullable=False, index=True
    )
    id_portal: Mapped[int] = mapped_column(
        Integer, ForeignKey("portal_origen.id_portal", ondelete="RESTRICT"), nullable=False, index=True
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'recibida'"))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # SOLO columnas no personales de la fuente + metadatos de la importacion (nunca DNI, correo ni nombre).
    payload_origen: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
