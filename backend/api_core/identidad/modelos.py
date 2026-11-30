"""Modelos de SV-07 Identidad y acceso: usuario y reclutador (seccion 7)."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api_core.core.db import Base


class Rol(enum.StrEnum):
    ADMIN = "admin"
    RECLUTADOR = "reclutador"
    CLIENTE = "cliente"


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        CheckConstraint("rol IN ('admin','reclutador','cliente')", name="rol_valido"),
        CheckConstraint("correo = lower(correo)", name="correo_normalizado"),
        CheckConstraint("intentos_fallidos >= 0", name="intentos_no_negativos"),
        CheckConstraint(
            "(rol = 'cliente') = (id_cliente IS NOT NULL)", name="cliente_coherente"
        ),
    )

    id_usuario: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    correo: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    hash_clave: Mapped[str] = mapped_column(String(255), nullable=False)  # Argon2id
    rol: Mapped[str] = mapped_column(String(20), nullable=False)
    activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )

    # Bloqueo por intentos fallidos (RNF-03)
    intentos_fallidos: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # MFA TOTP: secreto cifrado a nivel de aplicacion (AES-256-GCM), nunca en claro
    mfa_activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    secreto_mfa: Mapped[bytes | None] = mapped_column(LargeBinary)
    mfa_ultimo_paso: Mapped[int | None] = mapped_column(
        BigInteger
    )  # anti-repeticion de codigos TOTP

    # Aislamiento por cliente: un usuario `cliente` pertenece a UNA empresa; los demas roles no tienen cliente.
    id_cliente: Mapped[Any | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cliente.id_cliente", ondelete="RESTRICT"),
        index=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    reclutador: Mapped["Reclutador | None"] = relationship(
        back_populates="usuario", uselist=False
    )


class Reclutador(Base):
    __tablename__ = "reclutador"

    id_reclutador: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    id_usuario: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        unique=True,
        nullable=False,  # relacion 1-1
    )
    nombres: Mapped[str] = mapped_column(String(120), nullable=False)
    cargo: Mapped[str | None] = mapped_column(String(80))

    usuario: Mapped[Usuario] = relationship(back_populates="reclutador")


class TokenRefresco(Base):
    """Token de refresco opaco. Solo se guarda su SHA-256. Rotacion en cada uso; `familia` agrupa la cadena."""

    __tablename__ = "token_refresco"

    id_token: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    id_usuario: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    familia: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    hash_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CodigoRecuperacionMfa(Base):
    """Codigo de recuperacion de un solo uso (solo se guarda su HMAC)."""

    __tablename__ = "codigo_recuperacion_mfa"

    id_codigo: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    id_usuario: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hash_codigo: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
