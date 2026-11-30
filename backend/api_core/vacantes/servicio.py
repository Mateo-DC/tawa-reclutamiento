"""SV-01 (parte vacantes). Reglas de visibilidad:
- admin: todas · reclutador: solo las que tiene asignadas · cliente: solo las de SU empresa y nunca los borradores.
Lo que un usuario no puede ver responde 404 (no 403): no se revela la existencia.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.clientes.modelos import Cliente
from api_core.core.auditoria import registrar
from api_core.core.errores import ErrorNegocio
from api_core.core.paginacion import codificar_cursor, decodificar_cursor
from api_core.identidad.modelos import Reclutador, Rol, Usuario
from api_core.identidad.perfil import id_reclutador_de
from api_core.postulaciones.modelos import Postulacion
from api_core.vacantes import estados
from api_core.vacantes.esquemas import VacanteActualizar, VacanteCrear, VacanteSalida
from api_core.vacantes.modelos import Vacante


def _no_encontrada() -> ErrorNegocio:
    return ErrorNegocio("VACANTE_NO_ENCONTRADA", "Vacante no encontrada.", 404)


def _consulta() -> Any:
    total = (
        select(func.count())
        .select_from(Postulacion)
        .where(Postulacion.id_vacante == Vacante.id_vacante)
        .correlate(Vacante)
        .scalar_subquery()
    )
    return (
        select(Vacante, Cliente.razon_social, Reclutador.nombres, total.label("total_postulaciones"))
        .join(Cliente, Cliente.id_cliente == Vacante.id_cliente)
        .join(Reclutador, Reclutador.id_reclutador == Vacante.id_reclutador)
    )


def _salida(fila: Any) -> VacanteSalida:
    v, cliente, reclutador, total = fila
    return VacanteSalida(
        **{
            c: getattr(v, c)
            for c in (
                "id_vacante",
                "id_cliente",
                "id_reclutador",
                "cargo",
                "descripcion",
                "ubicacion",
                "numero_posiciones",
                "estado",
                "fecha",
                "fecha_publicacion",
                "fecha_cierre",
                "motivo_cierre",
                "version",
                "actualizado_en",
            )
        },
        cliente=cliente,
        reclutador=reclutador,
        total_postulaciones=total,
    )


async def _visibilidad(sesion: AsyncSession, u: Usuario) -> list[ColumnElement[bool]]:
    if u.rol == Rol.ADMIN:
        return []
    if u.rol == Rol.RECLUTADOR:
        return [Vacante.id_reclutador == await id_reclutador_de(sesion, u)]
    if u.rol == Rol.CLIENTE:
        return [Vacante.id_cliente == u.id_cliente, Vacante.estado != "borrador"]
    return [Vacante.id_vacante.is_(None)]  # rol desconocido: nada


async def cargar(sesion: AsyncSession, u: Usuario, id_vacante: uuid.UUID, *, bloquear: bool = False) -> Vacante:
    """Devuelve la vacante si el usuario puede verla; si no, 404. `bloquear` => SELECT ... FOR UPDATE."""
    q = select(Vacante).where(Vacante.id_vacante == id_vacante, *await _visibilidad(sesion, u))
    if bloquear:
        q = q.with_for_update()
    v = (await sesion.execute(q)).scalar_one_or_none()
    if v is None:
        raise _no_encontrada()
    return v


async def obtener(sesion: AsyncSession, u: Usuario, id_vacante: uuid.UUID) -> VacanteSalida:
    q = _consulta().where(Vacante.id_vacante == id_vacante, *await _visibilidad(sesion, u))
    fila = (await sesion.execute(q)).first()
    if fila is None:
        raise _no_encontrada()
    return _salida(fila)


async def listar(
    sesion: AsyncSession,
    u: Usuario,
    *,
    estado: str | None,
    id_cliente: uuid.UUID | None,
    id_reclutador: uuid.UUID | None,
    q: str | None,
    limite: int,
    cursor: str | None,
) -> tuple[list[VacanteSalida], str | None]:
    consulta = (
        _consulta().where(*await _visibilidad(sesion, u)).order_by(Vacante.fecha.desc(), Vacante.id_vacante.desc())
    )
    if estado:
        consulta = consulta.where(Vacante.estado == estado)
    if id_cliente:
        consulta = consulta.where(Vacante.id_cliente == id_cliente)
    if id_reclutador:
        consulta = consulta.where(Vacante.id_reclutador == id_reclutador)  # se compone con la visibilidad: no la amplia
    if q:
        esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        consulta = consulta.where(Vacante.cargo.ilike(f"%{esc}%", escape="\\"))
    if cursor:
        c = decodificar_cursor(cursor, {"f", "i"})
        try:
            pos = (datetime.fromisoformat(str(c["f"])), uuid.UUID(str(c["i"])))
        except ValueError:
            raise ErrorNegocio("CURSOR_INVALIDO", "El cursor de paginacion no es valido.", 422) from None
        consulta = consulta.where(tuple_(Vacante.fecha, Vacante.id_vacante) < tuple_(*pos))
    filas = list((await sesion.execute(consulta.limit(limite + 1))).all())
    siguiente = None
    if len(filas) > limite:
        v = filas[limite - 1][0]
        siguiente = codificar_cursor({"f": v.fecha.isoformat(), "i": str(v.id_vacante)})
    return [_salida(f) for f in filas[:limite]], siguiente


async def _reclutador_valido(sesion: AsyncSession, id_reclutador: uuid.UUID) -> None:
    ok = (
        await sesion.execute(
            select(Usuario.activo)
            .join(Reclutador, Reclutador.id_usuario == Usuario.id_usuario)
            .where(Reclutador.id_reclutador == id_reclutador)
        )
    ).scalar_one_or_none()
    if ok is None:
        raise ErrorNegocio("RECLUTADOR_NO_ENCONTRADO", "El reclutador indicado no existe.", 422)
    if not ok:
        raise ErrorNegocio("RECLUTADOR_INACTIVO", "El reclutador indicado esta desactivado.", 409)


async def crear(sesion: AsyncSession, actor: Usuario, datos: VacanteCrear, ip: str | None) -> VacanteSalida:
    cliente = await sesion.get(Cliente, datos.id_cliente)
    if cliente is None:
        raise ErrorNegocio("CLIENTE_NO_ENCONTRADO", "Cliente no encontrado.", 404)
    if not cliente.activo:
        raise ErrorNegocio("CLIENTE_INACTIVO", "El cliente esta desactivado.", 409)

    if actor.rol == Rol.RECLUTADOR:
        propio = await id_reclutador_de(sesion, actor)
        if propio is None:
            raise ErrorNegocio("ACCESO_DENEGADO", "No tiene perfil de reclutador.", 403)
        if datos.id_reclutador not in (None, propio):
            raise ErrorNegocio("ACCESO_DENEGADO", "Solo un administrador puede asignar a otro reclutador.", 403)
        id_reclutador = propio
    else:
        if datos.id_reclutador is None:
            raise ErrorNegocio("RECLUTADOR_REQUERIDO", "Indique el reclutador asignado.", 422)
        await _reclutador_valido(sesion, datos.id_reclutador)
        id_reclutador = datos.id_reclutador

    v = Vacante(
        id_cliente=datos.id_cliente,
        id_reclutador=id_reclutador,
        cargo=datos.cargo,
        descripcion=datos.descripcion,
        ubicacion=datos.ubicacion,
        numero_posiciones=datos.numero_posiciones,
        estado="borrador",
    )
    sesion.add(v)
    await sesion.flush()
    registrar(
        sesion,
        accion="vacante_creada",
        entidad="vacante",
        id_usuario=actor.id_usuario,
        id_entidad=str(v.id_vacante),
        ip=ip,
    )
    await sesion.commit()
    return await obtener(sesion, actor, v.id_vacante)


def _tocar(v: Vacante) -> None:
    v.version += 1
    v.actualizado_en = datetime.now(UTC)


async def actualizar(
    sesion: AsyncSession, actor: Usuario, id_vacante: uuid.UUID, datos: VacanteActualizar, ip: str | None
) -> VacanteSalida:
    v = await cargar(sesion, actor, id_vacante, bloquear=True)
    if v.estado not in estados.EDITABLES:
        raise ErrorNegocio("VACANTE_CERRADA", "Una vacante cerrada no se puede modificar.", 409)
    if datos.version != v.version:
        raise ErrorNegocio(
            "VERSION_DESACTUALIZADA",
            "La vacante fue modificada por otra persona. Recargue.",
            409,
            {"version_actual": v.version},
        )
    cambios = sorted(datos.model_fields_set - {"version"})
    if "id_reclutador" in cambios:
        if actor.rol != Rol.ADMIN:
            raise ErrorNegocio("ACCESO_DENEGADO", "Solo un administrador puede reasignar el reclutador.", 403)
        if datos.id_reclutador is None:
            raise ErrorNegocio("VALOR_REQUERIDO", "id_reclutador no puede ser nulo.", 422)
        await _reclutador_valido(sesion, datos.id_reclutador)
    for campo in cambios:
        valor = getattr(datos, campo)
        if campo in {"cargo", "numero_posiciones", "id_reclutador"} and valor is None:
            raise ErrorNegocio("VALOR_REQUERIDO", f"{campo} no puede ser nulo.", 422)
        setattr(v, campo, valor)
    _tocar(v)
    registrar(
        sesion,
        accion="vacante_actualizada",
        entidad="vacante",
        id_usuario=actor.id_usuario,
        id_entidad=str(id_vacante),
        ip=ip,
        detalle={"campos": cambios},
    )
    if "id_reclutador" in cambios:
        registrar(
            sesion,
            accion="vacante_reasignada",
            entidad="vacante",
            id_usuario=actor.id_usuario,
            id_entidad=str(id_vacante),
            ip=ip,
        )
    await sesion.commit()
    return await obtener(sesion, actor, id_vacante)


def _exigir_transicion(v: Vacante, destino: str) -> None:
    if not estados.puede_transicionar(v.estado, destino):
        raise ErrorNegocio(
            "TRANSICION_INVALIDA",
            f"No se puede pasar de '{v.estado}' a '{destino}'.",
            409,
            {"estado_actual": v.estado, "destino": destino},
        )


async def _cambiar(sesion: AsyncSession, actor: Usuario, v: Vacante, destino: str, ip: str | None) -> None:
    origen = v.estado
    v.estado = destino
    _tocar(v)
    registrar(
        sesion,
        accion=f"vacante_{destino}",
        entidad="vacante",
        id_usuario=actor.id_usuario,
        id_entidad=str(v.id_vacante),
        ip=ip,
        detalle={"de": origen, "a": destino},
    )


async def publicar(sesion: AsyncSession, actor: Usuario, id_vacante: uuid.UUID, ip: str | None) -> VacanteSalida:
    v = await cargar(sesion, actor, id_vacante, bloquear=True)
    _exigir_transicion(v, "publicada")
    faltan = estados.campos_faltantes_para_publicar(v)
    if faltan:
        raise ErrorNegocio(
            "VACANTE_INCOMPLETA", "Complete los datos obligatorios antes de publicar.", 422, {"faltantes": faltan}
        )
    cliente = await sesion.get(Cliente, v.id_cliente)
    if cliente is None or not cliente.activo:
        raise ErrorNegocio("CLIENTE_INACTIVO", "El cliente esta desactivado.", 409)
    v.fecha_publicacion = datetime.now(UTC)
    await _cambiar(sesion, actor, v, "publicada", ip)
    await sesion.commit()
    return await obtener(sesion, actor, id_vacante)


async def retirar(sesion: AsyncSession, actor: Usuario, id_vacante: uuid.UUID, ip: str | None) -> VacanteSalida:
    v = await cargar(sesion, actor, id_vacante, bloquear=True)
    _exigir_transicion(v, "borrador")
    n = (
        await sesion.execute(select(func.count()).select_from(Postulacion).where(Postulacion.id_vacante == id_vacante))
    ).scalar_one()
    if n:
        raise ErrorNegocio(
            "VACANTE_CON_POSTULACIONES",
            "No se puede retirar una vacante que ya tiene postulaciones.",
            409,
            {"total_postulaciones": n},
        )
    v.fecha_publicacion = None
    await _cambiar(sesion, actor, v, "borrador", ip)
    await sesion.commit()
    return await obtener(sesion, actor, id_vacante)


async def cerrar(
    sesion: AsyncSession, actor: Usuario, id_vacante: uuid.UUID, motivo: str, ip: str | None
) -> VacanteSalida:
    v = await cargar(sesion, actor, id_vacante, bloquear=True)
    _exigir_transicion(v, "cerrada")
    v.fecha_cierre = datetime.now(UTC)
    v.motivo_cierre = motivo
    await _cambiar(sesion, actor, v, "cerrada", ip)
    await sesion.commit()
    return await obtener(sesion, actor, id_vacante)
