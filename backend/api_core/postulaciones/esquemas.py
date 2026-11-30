import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from api_core.core.esquemas import Estricto

EstadoPostulacion = Literal["recibida", "preseleccionada", "entrevista", "finalista", "seleccionada", "descartada"]


class ErrorFila(BaseModel):
    fila: int
    codigo: str
    mensaje: str = Field(description="Nunca incluye valores de la fila (pueden ser datos personales)")


class ResultadoImportacion(BaseModel):
    simulacion: bool
    archivo_sha256: str
    filas_leidas: int
    candidatos_nuevos: int
    candidatos_existentes: int = Field(description="Reutilizados por DNI exacto; nunca se modifican ni fusionan")
    postulaciones_creadas: int
    ya_postulados: int
    duplicados_en_archivo: int
    filas_con_error: int
    errores: list[ErrorFila]
    errores_truncados: bool
    advertencias: dict[str, int]
    columnas_ignoradas: list[str] = Field(description="Encabezados no reconocidos: no se guardan")
    estado_vacante: str


class CandidatoResumen(BaseModel):
    id_candidato: uuid.UUID
    nombre_completo: str
    dni_enmascarado: str = Field(examples=["*****678"])
    telefono: str | None


class PostulacionSalida(BaseModel):
    id_postulacion: uuid.UUID
    id_vacante: uuid.UUID
    candidato: CandidatoResumen
    portal: str
    estado: EstadoPostulacion
    fecha: datetime


class PaginaPostulaciones(BaseModel):
    items: list[PostulacionSalida]
    siguiente_cursor: str | None = None


class DniRevelado(BaseModel):
    dni: str


class PortalSalida(BaseModel):
    id_portal: int
    nombre: str
    tipo: Literal["API", "archivo"]
    activo: bool


class PortalCrear(Estricto):
    nombre: str = Field(min_length=2, max_length=80)
    tipo: Literal["API", "archivo"]


class PortalActualizar(Estricto):
    nombre: str | None = Field(default=None, min_length=2, max_length=80)
    activo: bool | None = None


class CambioEstadoPostulacion(Estricto):
    estado_actual: EstadoPostulacion
    estado: EstadoPostulacion


class EstadoPostulacionSalida(BaseModel):
    estado: EstadoPostulacion
