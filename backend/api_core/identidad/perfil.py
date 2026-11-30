"""Acceso al perfil de reclutador del usuario autenticado."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.identidad.modelos import Reclutador, Rol, Usuario


async def id_reclutador_de(sesion: AsyncSession, u: Usuario) -> uuid.UUID | None:
    if u.rol != Rol.RECLUTADOR:
        return None
    return (
        await sesion.execute(select(Reclutador.id_reclutador).where(Reclutador.id_usuario == u.id_usuario))
    ).scalar()
