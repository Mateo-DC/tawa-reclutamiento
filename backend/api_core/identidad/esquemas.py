"""Contratos Pydantic de SV-07."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

RolTexto = Literal["admin", "reclutador", "cliente"]


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SolicitudLogin(_Estricto):
    correo: EmailStr = Field(examples=["reclutadora@tawa.pe"])
    clave: str = Field(min_length=1, max_length=256)


class Tokens(BaseModel):
    acceso: str
    refresco: str
    tipo_token: Literal["Bearer"] = "Bearer"  # noqa: S105 - esquema HTTP, no es un secreto
    expira_en: int = Field(description="Segundos de vigencia del token de acceso")


class RespuestaLogin(BaseModel):
    estado: Literal["autenticado", "mfa_requerido", "mfa_enrolamiento_requerido"]
    tokens: Tokens | None = None
    token_mfa: str | None = Field(default=None, description="Token temporal para el paso MFA (5 min)")


class SolicitudRefresco(_Estricto):
    refresco: str = Field(min_length=20, max_length=200)


class SolicitudMfaVerificar(_Estricto):
    token_mfa: str = Field(min_length=20, max_length=2000)
    codigo: str = Field(min_length=6, max_length=24, description="TOTP de 6 digitos o codigo de recuperacion")


class SolicitudMfaEnrolar(_Estricto):
    token_mfa: str = Field(min_length=20, max_length=2000)


class RespuestaMfaEnrolar(BaseModel):
    secreto: str = Field(description="Secreto Base32 (se muestra una sola vez)")
    uri_otpauth: str


class SolicitudMfaActivar(_Estricto):
    token_mfa: str = Field(min_length=20, max_length=2000)
    codigo: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class RespuestaMfaActivar(BaseModel):
    tokens: Tokens
    codigos_recuperacion: list[str] = Field(description="Se muestran una sola vez; de un solo uso")


class SolicitudCambioClave(_Estricto):
    clave_actual: str = Field(min_length=1, max_length=256)
    clave_nueva: str = Field(min_length=1, max_length=256)


class UsuarioSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_usuario: uuid.UUID
    correo: str
    rol: RolTexto
    activo: bool
    mfa_activo: bool
    bloqueado_hasta: datetime | None
    id_cliente: uuid.UUID | None
    creado_en: datetime


class SolicitudCrearUsuario(_Estricto):
    correo: EmailStr
    clave: str = Field(min_length=1, max_length=256)
    rol: RolTexto
    nombres: str | None = Field(default=None, min_length=2, max_length=120)
    cargo: str | None = Field(default=None, max_length=80)
    id_cliente: uuid.UUID | None = None

    @model_validator(mode="after")
    def _coherencia(self) -> Self:
        if self.rol == "reclutador" and not self.nombres:
            raise ValueError("nombres es obligatorio para el rol reclutador")
        if self.rol == "cliente" and self.id_cliente is None:
            raise ValueError("id_cliente es obligatorio para el rol cliente")
        if self.rol != "cliente" and self.id_cliente is not None:
            raise ValueError("id_cliente solo aplica al rol cliente")
        return self


class SolicitudActualizarUsuario(_Estricto):
    activo: bool


class PaginaUsuarios(BaseModel):
    items: list[UsuarioSalida]
    siguiente_cursor: uuid.UUID | None = None


class ReclutadorSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_reclutador: uuid.UUID
    nombres: str


class PaginaReclutadores(BaseModel):
    items: list[ReclutadorSalida]
    siguiente_cursor: uuid.UUID | None = None
