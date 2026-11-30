import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from api_core.core.esquemas import Estricto

EstadoVacante = Literal["borrador", "publicada", "en_proceso", "cerrada"]


class VacanteCrear(Estricto):
    id_cliente: uuid.UUID
    cargo: str = Field(min_length=3, max_length=150, examples=["Analista de Datos Senior"])
    descripcion: str | None = Field(default=None, max_length=10000)
    ubicacion: str | None = Field(default=None, max_length=120)
    numero_posiciones: int = Field(default=1, ge=1, le=500)
    id_reclutador: uuid.UUID | None = Field(
        default=None, description="Obligatorio para admin. El reclutador se asigna a si mismo."
    )


class VacanteActualizar(Estricto):
    version: int = Field(ge=1, description="Version leida; si cambio, se responde 409 (concurrencia optimista)")
    cargo: str | None = Field(default=None, min_length=3, max_length=150)
    descripcion: str | None = Field(default=None, max_length=10000)
    ubicacion: str | None = Field(default=None, max_length=120)
    numero_posiciones: int | None = Field(default=None, ge=1, le=500)
    id_reclutador: uuid.UUID | None = Field(default=None, description="Reasignacion: solo admin")

    @model_validator(mode="after")
    def _algun_cambio(self) -> Self:
        if not (self.model_fields_set - {"version"}):
            raise ValueError("Indique al menos un campo a modificar")
        return self


class CerrarVacante(Estricto):
    motivo: str = Field(min_length=5, max_length=500, examples=["Posicion cubierta por un candidato interno"])


class VacanteSalida(BaseModel):
    id_vacante: uuid.UUID
    id_cliente: uuid.UUID
    cliente: str
    id_reclutador: uuid.UUID
    reclutador: str
    cargo: str
    descripcion: str | None
    ubicacion: str | None
    numero_posiciones: int
    estado: EstadoVacante
    fecha: datetime
    fecha_publicacion: datetime | None
    fecha_cierre: datetime | None
    motivo_cierre: str | None
    version: int
    actualizado_en: datetime
    total_postulaciones: int


class PaginaVacantes(BaseModel):
    items: list[VacanteSalida]
    siguiente_cursor: str | None = None
