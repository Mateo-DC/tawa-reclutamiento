"""Registro central de modelos (lo importa Alembic para autogenerar y validar migraciones)."""

from api_core.core.auditoria import Auditoria
from api_core.core.db import Base
from api_core.identidad.modelos import Reclutador, Usuario

__all__ = ["Auditoria", "Base", "Reclutador", "Usuario"]
