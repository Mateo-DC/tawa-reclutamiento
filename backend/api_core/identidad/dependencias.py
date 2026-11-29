"""Dependencias FastAPI de SV-07: usuario actual y RBAC por endpoint (RNF-03)."""

import ipaddress
import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.core import seguridad
from api_core.core.auditoria import registrar
from api_core.core.config import Configuracion, obtener_configuracion
from api_core.core.db import obtener_sesion
from api_core.core.errores import ErrorNegocio
from api_core.identidad.modelos import Usuario

_esquema = HTTPBearer(auto_error=False, description="JWT de acceso (15 min)")
Sesion = Annotated[AsyncSession, Depends(obtener_sesion)]
Cfg = Annotated[Configuracion, Depends(obtener_configuracion)]


def ip_cliente(request: Request, cfg: Configuracion) -> str | None:
    """IP de origen. X-Forwarded-For solo se acepta si el par directo pertenece a `proxies_confiables`."""
    par = request.client.host if request.client else None
    if par is None:
        return None
    redes = []
    for r in filter(None, (x.strip() for x in cfg.proxies_confiables.split(","))):
        try:
            redes.append(ipaddress.ip_network(r, strict=False))
        except ValueError:
            continue
    try:
        if any(ipaddress.ip_address(par) in red for red in redes):
            reenviada = request.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
            if reenviada:
                return str(ipaddress.ip_address(reenviada))
    except ValueError:
        pass
    return par


async def obtener_ip(request: Request, cfg: Cfg) -> str | None:
    return ip_cliente(request, cfg)


IP = Annotated[str | None, Depends(obtener_ip)]


async def usuario_actual(
    sesion: Sesion, credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(_esquema)]
) -> Usuario:
    if credenciales is None:
        raise ErrorNegocio("NO_AUTENTICADO", "Se requiere autenticacion.", 401)
    carga = seguridad.decodificar_jwt(credenciales.credentials, seguridad.TIPO_ACCESO)
    # Se consulta la BD en cada solicitud: desactivar un usuario surte efecto de inmediato, y el rol vigente
    # es el de la BD (no el del token).
    u = await sesion.get(Usuario, uuid.UUID(carga["sub"]))
    if u is None or not u.activo:
        raise ErrorNegocio("NO_AUTENTICADO", "Se requiere autenticacion.", 401)
    return u


UsuarioActual = Annotated[Usuario, Depends(usuario_actual)]


def requiere_rol(*roles: str) -> Callable[..., Coroutine[Any, Any, Usuario]]:
    async def _verificar(request: Request, u: UsuarioActual, sesion: Sesion, ip: IP) -> Usuario:
        if u.rol not in roles:
            registrar(
                sesion,
                accion="acceso_denegado",
                entidad="endpoint",
                id_usuario=u.id_usuario,
                ip=ip,
                detalle={"metodo": request.method, "ruta": getattr(request.scope.get("route"), "path", "?")},
            )
            await sesion.commit()
            raise ErrorNegocio("ACCESO_DENEGADO", "No tiene permiso para esta operacion.", 403)
        return u

    return _verificar
