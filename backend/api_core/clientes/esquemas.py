import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from api_core.core.esquemas import Estricto
from api_core.core.validaciones import ruc_valido


class ClienteCrear(Estricto):
    razon_social: str = Field(min_length=2, max_length=200, examples=["Minera Andina S.A.C."])
    ruc: str = Field(pattern=r"^\d{11}$", examples=["20100070970"])
    contacto: str | None = Field(default=None, max_length=300)

    @field_validator("ruc")
    @classmethod
    def _ruc(cls, v: str) -> str:
        if not ruc_valido(v):
            raise ValueError("RUC invalido (prefijo o digito verificador incorrectos)")
        return v


class ClienteActualizar(Estricto):
    razon_social: str | None = Field(default=None, min_length=2, max_length=200)
    contacto: str | None = Field(default=None, max_length=300)
    activo: bool | None = Field(default=None, description="Solo admin")

    @model_validator(mode="after")
    def _algun_campo(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Indique al menos un campo a actualizar")
        return self


class ClienteSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_cliente: uuid.UUID
    razon_social: str
    ruc: str
    contacto: str | None
    activo: bool
    creado_en: datetime


class PaginaClientes(BaseModel):
    items: list[ClienteSalida]
    siguiente_cursor: str | None = None
