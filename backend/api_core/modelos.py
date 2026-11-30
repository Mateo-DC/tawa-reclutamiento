"""Registro central de modelos (lo importa Alembic para autogenerar y validar migraciones)."""

from api_core.clientes.modelos import Cliente
from api_core.core.auditoria import Auditoria
from api_core.core.db import Base
from api_core.identidad.modelos import CodigoRecuperacionMfa, Reclutador, TokenRefresco, Usuario
from api_core.postulaciones.modelos import Candidato, PortalOrigen, Postulacion
from api_core.vacantes.modelos import Vacante

__all__ = [
    "Auditoria",
    "Base",
    "Candidato",
    "Cliente",
    "CodigoRecuperacionMfa",
    "PortalOrigen",
    "Postulacion",
    "Reclutador",
    "TokenRefresco",
    "Usuario",
    "Vacante",
]
