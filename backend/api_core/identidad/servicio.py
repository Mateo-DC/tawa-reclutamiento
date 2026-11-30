"""Logica de SV-07: autenticacion, MFA, refresco, bloqueo y administracion de usuarios.

Convenciones:
- Cada operacion hace commit explicito ANTES de lanzar un error cuando ya hubo cambios que deben persistir
  (contador de intentos, auditoria del rechazo).
- La auditoria no incluye datos personales: solo identificadores, acciones y motivos codificados.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.clientes.modelos import Cliente
from api_core.core import cifrado, seguridad
from api_core.core.auditoria import registrar
from api_core.core.config import Configuracion
from api_core.core.errores import ErrorNegocio
from api_core.identidad import totp
from api_core.identidad.esquemas import (
    RespuestaLogin,
    RespuestaMfaActivar,
    RespuestaMfaEnrolar,
    SolicitudCrearUsuario,
    Tokens,
)
from api_core.identidad.modelos import CodigoRecuperacionMfa, Reclutador, Rol, TokenRefresco, Usuario
from api_core.identidad.politica_clave import validar_clave

N_CODIGOS_RECUPERACION = 10


def normalizar_correo(correo: str) -> str:
    return correo.strip().lower()


def _err_credenciales() -> ErrorNegocio:
    return ErrorNegocio("CREDENCIALES_INVALIDAS", "Correo o clave incorrectos.", 401)


def _err_clave_debil(problemas: list[str]) -> ErrorNegocio:
    return ErrorNegocio("CLAVE_NO_PERMITIDA", "La clave no cumple la politica.", 422, {"problemas": problemas})


async def _por_correo(sesion: AsyncSession, correo: str) -> Usuario | None:
    return (
        await sesion.execute(select(Usuario).where(Usuario.correo == normalizar_correo(correo)))
    ).scalar_one_or_none()


def _segundos_restantes(hasta: datetime) -> int:
    return max(1, int((hasta - seguridad.ahora()).total_seconds()))


def _exigir_no_bloqueado(u: Usuario) -> None:
    if u.bloqueado_hasta and u.bloqueado_hasta > seguridad.ahora():
        raise ErrorNegocio(
            "CUENTA_BLOQUEADA",
            "Cuenta bloqueada temporalmente por intentos fallidos.",
            423,
            {"reintentar_en_segundos": _segundos_restantes(u.bloqueado_hasta)},
        )


async def _registrar_fallo(sesion: AsyncSession, u: Usuario, cfg: Configuracion, ip: str | None, motivo: str) -> None:
    """Incrementa el contador de forma atomica (sin perdida de actualizaciones bajo solicitudes paralelas)."""
    n = (
        await sesion.execute(
            update(Usuario)
            .where(Usuario.id_usuario == u.id_usuario)
            .values(intentos_fallidos=Usuario.intentos_fallidos + 1)
            .returning(Usuario.intentos_fallidos)
        )
    ).scalar_one()
    registrar(
        sesion, accion="login_fallido", entidad="usuario", id_usuario=u.id_usuario, ip=ip, detalle={"motivo": motivo}
    )
    if n >= cfg.max_intentos:
        hasta = seguridad.ahora() + timedelta(minutes=cfg.bloqueo_minutos)
        await sesion.execute(
            update(Usuario).where(Usuario.id_usuario == u.id_usuario).values(intentos_fallidos=0, bloqueado_hasta=hasta)
        )
        registrar(
            sesion,
            accion="bloqueo_cuenta",
            entidad="usuario",
            id_usuario=u.id_usuario,
            ip=ip,
            detalle={"minutos": cfg.bloqueo_minutos},
        )
    await sesion.commit()


async def _nuevo_refresco(sesion: AsyncSession, u: Usuario, cfg: Configuracion, familia: uuid.UUID) -> str:
    token = seguridad.generar_token_opaco()
    sesion.add(
        TokenRefresco(
            id_usuario=u.id_usuario,
            familia=familia,
            hash_token=seguridad.sha256_hex(token),
            expira_en=seguridad.ahora() + timedelta(days=cfg.refresco_dias),
        )
    )
    return token


def _tokens(u: Usuario, refresco: str, cfg: Configuracion) -> Tokens:
    extra = {"cli": str(u.id_cliente)} if u.id_cliente else None
    acceso = seguridad.crear_jwt(u.id_usuario, u.rol, seguridad.TIPO_ACCESO, cfg.jwt_acceso_minutos, extra)
    return Tokens(acceso=acceso, refresco=refresco, expira_en=cfg.jwt_acceso_minutos * 60)


async def _emitir_sesion(
    sesion: AsyncSession,
    u: Usuario,
    cfg: Configuracion,
    ip: str | None,
    accion: str,
    detalle: dict[str, str] | None = None,
) -> Tokens:
    await sesion.execute(
        update(Usuario).where(Usuario.id_usuario == u.id_usuario).values(intentos_fallidos=0, bloqueado_hasta=None)
    )
    refresco = await _nuevo_refresco(sesion, u, cfg, uuid.uuid4())
    registrar(sesion, accion=accion, entidad="usuario", id_usuario=u.id_usuario, ip=ip, detalle=detalle)
    await sesion.commit()
    return _tokens(u, refresco, cfg)


async def _revocar_familia(sesion: AsyncSession, familia: uuid.UUID) -> None:
    await sesion.execute(
        update(TokenRefresco)
        .where(TokenRefresco.familia == familia, TokenRefresco.revocado_en.is_(None))
        .values(revocado_en=seguridad.ahora())
    )


async def _revocar_todos(sesion: AsyncSession, id_usuario: uuid.UUID) -> None:
    await sesion.execute(
        update(TokenRefresco)
        .where(TokenRefresco.id_usuario == id_usuario, TokenRefresco.revocado_en.is_(None))
        .values(revocado_en=seguridad.ahora())
    )


# --------------------------------------------------------------------------- login


async def autenticar(
    sesion: AsyncSession, cfg: Configuracion, correo: str, clave: str, ip: str | None
) -> RespuestaLogin:
    u = await _por_correo(sesion, correo)
    if u is None:
        seguridad.verificar_clave_ficticia(clave)
        registrar(sesion, accion="login_fallido", entidad="usuario", ip=ip, detalle={"motivo": "desconocido"})
        await sesion.commit()
        raise _err_credenciales()

    if u.bloqueado_hasta and u.bloqueado_hasta > seguridad.ahora():
        registrar(sesion, accion="login_rechazado_bloqueo", entidad="usuario", id_usuario=u.id_usuario, ip=ip)
        await sesion.commit()
        _exigir_no_bloqueado(u)

    if not seguridad.verificar_clave(u.hash_clave, clave):
        await _registrar_fallo(sesion, u, cfg, ip, "clave_incorrecta")
        raise _err_credenciales()
    if not u.activo:
        registrar(sesion, accion="login_rechazado_inactivo", entidad="usuario", id_usuario=u.id_usuario, ip=ip)
        await sesion.commit()
        raise _err_credenciales()

    if seguridad.necesita_rehash(u.hash_clave):
        u.hash_clave = seguridad.hashear_clave(clave)

    if u.rol == Rol.ADMIN or u.mfa_activo:  # RNF-03: MFA obligatorio para admin
        enrolado = u.mfa_activo
        token = seguridad.crear_jwt(
            u.id_usuario,
            u.rol,
            seguridad.TIPO_PREAUTH_MFA if enrolado else seguridad.TIPO_PREAUTH_ENROLAR,
            cfg.jwt_preauth_minutos,
        )
        registrar(sesion, accion="login_paso1_ok", entidad="usuario", id_usuario=u.id_usuario, ip=ip)
        await sesion.commit()
        return RespuestaLogin(estado="mfa_requerido" if enrolado else "mfa_enrolamiento_requerido", token_mfa=token)

    return RespuestaLogin(estado="autenticado", tokens=await _emitir_sesion(sesion, u, cfg, ip, "login_ok"))


async def _usuario_preauth(sesion: AsyncSession, token: str, tipo: str) -> Usuario:
    carga = seguridad.decodificar_jwt(token, tipo)
    u = await sesion.get(Usuario, uuid.UUID(carga["sub"]))
    if u is None or not u.activo:
        raise ErrorNegocio("TOKEN_INVALIDO", "Token invalido.", 401)
    _exigir_no_bloqueado(u)
    return u


# --------------------------------------------------------------------------- MFA


async def verificar_mfa(
    sesion: AsyncSession, cfg: Configuracion, token_mfa: str, codigo: str, ip: str | None
) -> Tokens:
    u = await _usuario_preauth(sesion, token_mfa, seguridad.TIPO_PREAUTH_MFA)
    if not u.mfa_activo or u.secreto_mfa is None:
        raise ErrorNegocio("TOKEN_INVALIDO", "Token invalido.", 401)
    secreto = cifrado.descifrar(u.secreto_mfa, str(u.id_usuario).encode()).decode()

    codigo = codigo.strip()
    paso = totp.verificar(secreto, codigo, ultimo_paso=u.mfa_ultimo_paso)
    if paso is not None:
        # UPDATE condicional: dos solicitudes simultaneas con el mismo codigo no pueden ganar ambas.
        res = await sesion.execute(
            update(Usuario)
            .where(
                Usuario.id_usuario == u.id_usuario,
                (Usuario.mfa_ultimo_paso.is_(None)) | (Usuario.mfa_ultimo_paso < paso),
            )
            .values(mfa_ultimo_paso=paso)
            .returning(Usuario.id_usuario)
        )
        if res.first() is not None:
            return await _emitir_sesion(sesion, u, cfg, ip, "mfa_verificado")
    else:
        norm = totp.normalizar_codigo_recuperacion(codigo)
        if norm is not None:
            res = await sesion.execute(
                update(CodigoRecuperacionMfa)
                .where(
                    CodigoRecuperacionMfa.id_usuario == u.id_usuario,
                    CodigoRecuperacionMfa.hash_codigo == seguridad.hmac_codigo(norm),
                    CodigoRecuperacionMfa.usado_en.is_(None),
                )
                .values(usado_en=seguridad.ahora())
                .returning(CodigoRecuperacionMfa.id_codigo)
            )
            if res.first() is not None:
                return await _emitir_sesion(sesion, u, cfg, ip, "mfa_recuperacion_usada")
    await _registrar_fallo(sesion, u, cfg, ip, "mfa_incorrecto")
    raise ErrorNegocio("CODIGO_MFA_INVALIDO", "Codigo de verificacion incorrecto.", 401)


async def iniciar_enrolamiento_mfa(
    sesion: AsyncSession, cfg: Configuracion, token_mfa: str, ip: str | None
) -> RespuestaMfaEnrolar:
    u = await _usuario_preauth(sesion, token_mfa, seguridad.TIPO_PREAUTH_ENROLAR)
    if u.mfa_activo:
        raise ErrorNegocio("MFA_YA_ACTIVO", "El MFA ya esta activo.", 409)
    secreto = totp.generar_secreto()
    u.secreto_mfa = cifrado.cifrar(secreto.encode(), str(u.id_usuario).encode())  # pendiente hasta activar
    registrar(sesion, accion="mfa_enrolamiento_iniciado", entidad="usuario", id_usuario=u.id_usuario, ip=ip)
    await sesion.commit()
    return RespuestaMfaEnrolar(
        secreto=secreto, uri_otpauth=totp.uri_aprovisionamiento(secreto, u.correo, cfg.jwt_emisor)
    )


async def activar_mfa(
    sesion: AsyncSession, cfg: Configuracion, token_mfa: str, codigo: str, ip: str | None
) -> RespuestaMfaActivar:
    u = await _usuario_preauth(sesion, token_mfa, seguridad.TIPO_PREAUTH_ENROLAR)
    if u.mfa_activo:
        raise ErrorNegocio("MFA_YA_ACTIVO", "El MFA ya esta activo.", 409)
    if u.secreto_mfa is None:
        raise ErrorNegocio("MFA_SIN_ENROLAR", "Inicie el enrolamiento primero.", 409)
    secreto = cifrado.descifrar(u.secreto_mfa, str(u.id_usuario).encode()).decode()
    paso = totp.verificar(secreto, codigo)
    if paso is None:
        await _registrar_fallo(sesion, u, cfg, ip, "mfa_activacion_incorrecta")
        raise ErrorNegocio("CODIGO_MFA_INVALIDO", "Codigo de verificacion incorrecto.", 401)

    codigos = [totp.generar_codigo_recuperacion() for _ in range(N_CODIGOS_RECUPERACION)]
    await sesion.execute(delete(CodigoRecuperacionMfa).where(CodigoRecuperacionMfa.id_usuario == u.id_usuario))
    sesion.add_all(
        CodigoRecuperacionMfa(id_usuario=u.id_usuario, hash_codigo=seguridad.hmac_codigo(c)) for c in codigos
    )
    await sesion.execute(
        update(Usuario).where(Usuario.id_usuario == u.id_usuario).values(mfa_activo=True, mfa_ultimo_paso=paso)
    )
    tokens = await _emitir_sesion(sesion, u, cfg, ip, "mfa_activado")
    return RespuestaMfaActivar(tokens=tokens, codigos_recuperacion=codigos)


# --------------------------------------------------------------------------- sesion


async def refrescar(sesion: AsyncSession, cfg: Configuracion, refresco: str, ip: str | None) -> Tokens:
    ahora = seguridad.ahora()
    fila = (
        await sesion.execute(select(TokenRefresco).where(TokenRefresco.hash_token == seguridad.sha256_hex(refresco)))
    ).scalar_one_or_none()
    if fila is None or fila.revocado_en is not None:
        raise ErrorNegocio("TOKEN_INVALIDO", "Token invalido.", 401)
    if fila.usado_en is not None:  # reutilizacion: posible robo -> se invalida toda la cadena
        await _revocar_familia(sesion, fila.familia)
        registrar(sesion, accion="reuso_token_refresco", entidad="usuario", id_usuario=fila.id_usuario, ip=ip)
        await sesion.commit()
        raise ErrorNegocio("TOKEN_REUTILIZADO", "Token invalido.", 401)
    if fila.expira_en <= ahora:
        raise ErrorNegocio("TOKEN_EXPIRADO", "El token expiro.", 401)

    # Serializa las operaciones de refresco de una misma cadena: si dos solicitudes llegan con el mismo token,
    # la segunda espera, ve el token ya usado y revoca la cadena completa (incluido el token recien emitido).
    await sesion.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(fila.familia), 0))))
    u = await sesion.get(Usuario, fila.id_usuario)
    if u is None or not u.activo or (u.bloqueado_hasta is not None and u.bloqueado_hasta > ahora):
        await _revocar_familia(sesion, fila.familia)
        await sesion.commit()
        raise ErrorNegocio("TOKEN_INVALIDO", "Token invalido.", 401)

    consumido = await sesion.execute(
        update(TokenRefresco)
        .where(
            TokenRefresco.id_token == fila.id_token,
            TokenRefresco.usado_en.is_(None),
            TokenRefresco.revocado_en.is_(None),
        )
        .values(usado_en=ahora)
        .returning(TokenRefresco.id_token)
    )
    if consumido.first() is None:  # carrera: otra solicitud lo consumio primero
        await _revocar_familia(sesion, fila.familia)
        registrar(sesion, accion="reuso_token_refresco", entidad="usuario", id_usuario=fila.id_usuario, ip=ip)
        await sesion.commit()
        raise ErrorNegocio("TOKEN_REUTILIZADO", "Token invalido.", 401)

    nuevo = await _nuevo_refresco(sesion, u, cfg, fila.familia)
    registrar(sesion, accion="refresco_ok", entidad="usuario", id_usuario=u.id_usuario, ip=ip)
    await sesion.commit()
    return _tokens(u, nuevo, cfg)


async def cerrar_sesion(sesion: AsyncSession, refresco: str, ip: str | None) -> None:
    fila = (
        await sesion.execute(select(TokenRefresco).where(TokenRefresco.hash_token == seguridad.sha256_hex(refresco)))
    ).scalar_one_or_none()
    if fila is not None:
        await _revocar_familia(sesion, fila.familia)
        registrar(sesion, accion="logout", entidad="usuario", id_usuario=fila.id_usuario, ip=ip)
        await sesion.commit()


async def cambiar_clave(
    sesion: AsyncSession, cfg: Configuracion, u: Usuario, actual: str, nueva: str, ip: str | None
) -> None:
    if not seguridad.verificar_clave(u.hash_clave, actual):
        await _registrar_fallo(sesion, u, cfg, ip, "cambio_clave_actual_incorrecta")
        raise ErrorNegocio("CREDENCIALES_INVALIDAS", "La clave actual es incorrecta.", 401)
    problemas = validar_clave(nueva, u.correo)
    if problemas:
        raise _err_clave_debil(problemas)
    u.hash_clave = seguridad.hashear_clave(nueva)
    await _revocar_todos(sesion, u.id_usuario)  # cierra todas las sesiones
    registrar(sesion, accion="clave_cambiada", entidad="usuario", id_usuario=u.id_usuario, ip=ip)
    await sesion.commit()


# --------------------------------------------------------------------------- administracion


async def crear_usuario(
    sesion: AsyncSession, actor_id: uuid.UUID | None, datos: SolicitudCrearUsuario, ip: str | None
) -> Usuario:
    correo = normalizar_correo(datos.correo)
    problemas = validar_clave(datos.clave, correo)
    if problemas:
        raise _err_clave_debil(problemas)
    if datos.id_cliente is not None and await sesion.get(Cliente, datos.id_cliente) is None:
        raise ErrorNegocio("CLIENTE_NO_ENCONTRADO", "El cliente indicado no existe.", 422)
    u = Usuario(
        correo=correo, hash_clave=seguridad.hashear_clave(datos.clave), rol=datos.rol, id_cliente=datos.id_cliente
    )
    sesion.add(u)
    try:
        await sesion.flush()
    except IntegrityError:
        await sesion.rollback()
        raise ErrorNegocio("CORREO_EXISTENTE", "Ya existe un usuario con ese correo.", 409) from None
    if datos.rol == "reclutador" and datos.nombres:
        sesion.add(Reclutador(id_usuario=u.id_usuario, nombres=datos.nombres, cargo=datos.cargo))
    registrar(
        sesion,
        accion="usuario_creado",
        entidad="usuario",
        id_usuario=actor_id,
        id_entidad=str(u.id_usuario),
        ip=ip,
        detalle={"rol": datos.rol},
    )
    await sesion.commit()
    return u


async def _obtener(sesion: AsyncSession, id_usuario: uuid.UUID) -> Usuario:
    u = await sesion.get(Usuario, id_usuario)
    if u is None:
        raise ErrorNegocio("USUARIO_NO_ENCONTRADO", "Usuario no encontrado.", 404)
    return u


async def listar_usuarios(
    sesion: AsyncSession, limite: int, cursor: uuid.UUID | None
) -> tuple[list[Usuario], uuid.UUID | None]:
    q = select(Usuario).order_by(Usuario.id_usuario).limit(limite + 1)
    if cursor is not None:
        q = q.where(Usuario.id_usuario > cursor)
    filas = list((await sesion.execute(q)).scalars())
    siguiente = filas[limite - 1].id_usuario if len(filas) > limite else None
    return filas[:limite], siguiente


async def desbloquear(sesion: AsyncSession, actor_id: uuid.UUID, id_usuario: uuid.UUID, ip: str | None) -> Usuario:
    u = await _obtener(sesion, id_usuario)
    u.intentos_fallidos, u.bloqueado_hasta = 0, None
    registrar(
        sesion, accion="usuario_desbloqueado", entidad="usuario", id_usuario=actor_id, id_entidad=str(id_usuario), ip=ip
    )
    await sesion.commit()
    return u


async def cambiar_estado(
    sesion: AsyncSession, actor_id: uuid.UUID, id_usuario: uuid.UUID, activo: bool, ip: str | None
) -> Usuario:
    if id_usuario == actor_id and not activo:
        raise ErrorNegocio("AUTODESACTIVACION", "No puede desactivar su propia cuenta.", 409)
    u = await _obtener(sesion, id_usuario)
    u.activo = activo
    if not activo:
        await _revocar_todos(sesion, id_usuario)
    registrar(
        sesion,
        accion="usuario_activado" if activo else "usuario_desactivado",
        entidad="usuario",
        id_usuario=actor_id,
        id_entidad=str(id_usuario),
        ip=ip,
    )
    await sesion.commit()
    return u


async def reiniciar_mfa(sesion: AsyncSession, actor_id: uuid.UUID, id_usuario: uuid.UUID, ip: str | None) -> Usuario:
    """Procedimiento de emergencia (dispositivo perdido): el usuario deberá enrolar de nuevo en su proximo login."""
    u = await _obtener(sesion, id_usuario)
    u.mfa_activo, u.secreto_mfa, u.mfa_ultimo_paso = False, None, None
    await sesion.execute(delete(CodigoRecuperacionMfa).where(CodigoRecuperacionMfa.id_usuario == id_usuario))
    await _revocar_todos(sesion, id_usuario)
    registrar(
        sesion, accion="mfa_reiniciado", entidad="usuario", id_usuario=actor_id, id_entidad=str(id_usuario), ip=ip
    )
    await sesion.commit()
    return u
