"""Endpoints de autenticacion (/auth) y administracion de usuarios (/usuarios)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from api_core.core.errores import ErrorRespuesta
from api_core.identidad import servicio
from api_core.identidad.dependencias import IP, Cfg, Sesion, UsuarioActual, requiere_rol
from api_core.identidad.esquemas import (
    PaginaReclutadores,
    PaginaUsuarios,
    ReclutadorSalida,
    RespuestaLogin,
    RespuestaMfaActivar,
    RespuestaMfaEnrolar,
    SolicitudActualizarUsuario,
    SolicitudCambioClave,
    SolicitudCrearUsuario,
    SolicitudLogin,
    SolicitudMfaActivar,
    SolicitudMfaEnrolar,
    SolicitudMfaVerificar,
    SolicitudRefresco,
    Tokens,
    UsuarioSalida,
)
from api_core.identidad.modelos import Reclutador, Rol, Usuario

_ERR = {"model": ErrorRespuesta}
router_auth = APIRouter(prefix="/auth", tags=["Autenticacion"])
router_usuarios = APIRouter(prefix="/usuarios", tags=["Usuarios"])
SoloAdmin = Annotated[Usuario, Depends(requiere_rol(Rol.ADMIN))]


@router_auth.post(
    "/login", response_model=RespuestaLogin, responses={401: _ERR, 423: _ERR}, summary="Paso 1: correo y clave"
)
async def login(datos: SolicitudLogin, sesion: Sesion, cfg: Cfg, ip: IP) -> RespuestaLogin:
    return await servicio.autenticar(sesion, cfg, datos.correo, datos.clave, ip)


@router_auth.post(
    "/mfa/enrolar",
    response_model=RespuestaMfaEnrolar,
    responses={401: _ERR, 409: _ERR},
    summary="Genera el secreto TOTP (primer ingreso del admin)",
)
async def mfa_enrolar(datos: SolicitudMfaEnrolar, sesion: Sesion, cfg: Cfg, ip: IP) -> RespuestaMfaEnrolar:
    return await servicio.iniciar_enrolamiento_mfa(sesion, cfg, datos.token_mfa, ip)


@router_auth.post(
    "/mfa/activar",
    response_model=RespuestaMfaActivar,
    responses={401: _ERR, 409: _ERR, 423: _ERR},
    summary="Confirma el TOTP, activa MFA y entrega codigos de recuperacion",
)
async def mfa_activar(datos: SolicitudMfaActivar, sesion: Sesion, cfg: Cfg, ip: IP) -> RespuestaMfaActivar:
    return await servicio.activar_mfa(sesion, cfg, datos.token_mfa, datos.codigo, ip)


@router_auth.post(
    "/mfa/verificar",
    response_model=Tokens,
    responses={401: _ERR, 423: _ERR},
    summary="Paso 2: codigo TOTP o de recuperacion",
)
async def mfa_verificar(datos: SolicitudMfaVerificar, sesion: Sesion, cfg: Cfg, ip: IP) -> Tokens:
    return await servicio.verificar_mfa(sesion, cfg, datos.token_mfa, datos.codigo, ip)


@router_auth.post("/refresh", response_model=Tokens, responses={401: _ERR}, summary="Rota el token de refresco")
async def refresh(datos: SolicitudRefresco, sesion: Sesion, cfg: Cfg, ip: IP) -> Tokens:
    return await servicio.refrescar(sesion, cfg, datos.refresco, ip)


@router_auth.post("/logout", status_code=204, summary="Revoca la cadena de refresco (idempotente)")
async def logout(datos: SolicitudRefresco, sesion: Sesion, ip: IP) -> Response:
    await servicio.cerrar_sesion(sesion, datos.refresco, ip)
    return Response(status_code=204)


@router_auth.get("/yo", response_model=UsuarioSalida, responses={401: _ERR}, summary="Usuario autenticado")
async def yo(u: UsuarioActual) -> Usuario:
    return u


@router_auth.post(
    "/cambiar-clave",
    status_code=204,
    responses={401: _ERR, 422: _ERR},
    summary="Cambia la clave y cierra todas las sesiones",
)
async def cambiar_clave(datos: SolicitudCambioClave, u: UsuarioActual, sesion: Sesion, cfg: Cfg, ip: IP) -> Response:
    await servicio.cambiar_clave(sesion, cfg, u, datos.clave_actual, datos.clave_nueva, ip)
    return Response(status_code=204)


# ------------------------------------------------------------------ administracion (solo admin)


@router_usuarios.post(
    "",
    response_model=UsuarioSalida,
    status_code=201,
    responses={403: _ERR, 409: _ERR, 422: _ERR},
    summary="Crea un usuario",
)
async def crear_usuario(datos: SolicitudCrearUsuario, admin: SoloAdmin, sesion: Sesion, ip: IP) -> Usuario:
    return await servicio.crear_usuario(sesion, admin.id_usuario, datos, ip)


@router_usuarios.get("", response_model=PaginaUsuarios, responses={403: _ERR}, summary="Lista usuarios (cursor)")
async def listar_usuarios(
    _: SoloAdmin, sesion: Sesion, limite: Annotated[int, Query(ge=1, le=100)] = 50, cursor: uuid.UUID | None = None
) -> PaginaUsuarios:
    items, siguiente = await servicio.listar_usuarios(sesion, limite, cursor)
    return PaginaUsuarios(items=[UsuarioSalida.model_validate(i) for i in items], siguiente_cursor=siguiente)


@router_usuarios.get(
    "/reclutadores",
    response_model=PaginaReclutadores,
    responses={403: _ERR},
    summary="Catálogo de reclutadores activos para asignar vacantes",
)
async def listar_reclutadores(
    _: SoloAdmin, sesion: Sesion, limite: Annotated[int, Query(ge=1, le=100)] = 50, cursor: uuid.UUID | None = None
) -> PaginaReclutadores:
    consulta = (
        select(Reclutador)
        .join(Reclutador.usuario)
        .where(Usuario.activo.is_(True), Usuario.rol == Rol.RECLUTADOR)
        .order_by(Reclutador.id_reclutador)
        .limit(limite + 1)
    )
    if cursor:
        consulta = consulta.where(Reclutador.id_reclutador > cursor)
    filas = list((await sesion.scalars(consulta)).all())
    return PaginaReclutadores(
        items=[ReclutadorSalida.model_validate(fila) for fila in filas[:limite]],
        siguiente_cursor=filas[limite - 1].id_reclutador if len(filas) > limite else None,
    )


@router_usuarios.patch(
    "/{id_usuario}",
    response_model=UsuarioSalida,
    responses={403: _ERR, 404: _ERR, 409: _ERR},
    summary="Activa o desactiva un usuario",
)
async def actualizar_usuario(
    id_usuario: uuid.UUID, datos: SolicitudActualizarUsuario, admin: SoloAdmin, sesion: Sesion, ip: IP
) -> Usuario:
    return await servicio.cambiar_estado(sesion, admin.id_usuario, id_usuario, datos.activo, ip)


@router_usuarios.post(
    "/{id_usuario}/desbloquear",
    response_model=UsuarioSalida,
    responses={403: _ERR, 404: _ERR},
    summary="Desbloqueo manual",
)
async def desbloquear(id_usuario: uuid.UUID, admin: SoloAdmin, sesion: Sesion, ip: IP) -> Usuario:
    return await servicio.desbloquear(sesion, admin.id_usuario, id_usuario, ip)


@router_usuarios.post(
    "/{id_usuario}/mfa/reiniciar",
    response_model=UsuarioSalida,
    responses={403: _ERR, 404: _ERR},
    summary="Reinicia el MFA (dispositivo perdido)",
)
async def reiniciar_mfa(id_usuario: uuid.UUID, admin: SoloAdmin, sesion: Sesion, ip: IP) -> Usuario:
    return await servicio.reiniciar_mfa(sesion, admin.id_usuario, id_usuario, ip)
