"""SV-01 (parte clientes). El rol `cliente` solo ve su propia empresa (404 para las demas: no revela existencia)."""

import uuid

from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.clientes.esquemas import ClienteActualizar, ClienteCrear
from api_core.clientes.modelos import Cliente
from api_core.core.auditoria import registrar
from api_core.core.errores import ErrorNegocio
from api_core.core.paginacion import codificar_cursor, decodificar_cursor
from api_core.identidad.modelos import Rol, Usuario


def _no_encontrado() -> ErrorNegocio:
    return ErrorNegocio("CLIENTE_NO_ENCONTRADO", "Cliente no encontrado.", 404)


def _escapar_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def crear(sesion: AsyncSession, actor: Usuario, datos: ClienteCrear, ip: str | None) -> Cliente:
    c = Cliente(razon_social=datos.razon_social, ruc=datos.ruc, contacto=datos.contacto)
    sesion.add(c)
    try:
        await sesion.flush()
    except IntegrityError:
        await sesion.rollback()
        raise ErrorNegocio("RUC_EXISTENTE", "Ya existe un cliente con ese RUC.", 409) from None
    registrar(
        sesion,
        accion="cliente_creado",
        entidad="cliente",
        id_usuario=actor.id_usuario,
        id_entidad=str(c.id_cliente),
        ip=ip,
    )
    await sesion.commit()
    await sesion.refresh(c)
    return c


async def obtener(sesion: AsyncSession, actor: Usuario, id_cliente: uuid.UUID) -> Cliente:
    if actor.rol == Rol.CLIENTE and actor.id_cliente != id_cliente:
        raise _no_encontrado()
    c = await sesion.get(Cliente, id_cliente)
    if c is None:
        raise _no_encontrado()
    return c


async def listar(
    sesion: AsyncSession, actor: Usuario, q: str | None, activo: bool | None, limite: int, cursor: str | None
) -> tuple[list[Cliente], str | None]:
    consulta = select(Cliente).order_by(Cliente.razon_social, Cliente.id_cliente).limit(limite + 1)
    if actor.rol == Rol.CLIENTE:
        consulta = consulta.where(Cliente.id_cliente == actor.id_cliente)
    if q:
        consulta = consulta.where(Cliente.razon_social.ilike(f"%{_escapar_like(q)}%", escape="\\"))
    if activo is not None:
        consulta = consulta.where(Cliente.activo == activo)
    if cursor:
        c = decodificar_cursor(cursor, {"r", "i"})
        try:
            pos = uuid.UUID(str(c["i"]))
        except ValueError:
            raise ErrorNegocio("CURSOR_INVALIDO", "El cursor de paginacion no es valido.", 422) from None
        consulta = consulta.where(tuple_(Cliente.razon_social, Cliente.id_cliente) > tuple_(str(c["r"]), pos))
    filas = list((await sesion.execute(consulta)).scalars())
    siguiente = None
    if len(filas) > limite:
        ultimo = filas[limite - 1]
        siguiente = codificar_cursor({"r": ultimo.razon_social, "i": str(ultimo.id_cliente)})
    return filas[:limite], siguiente


async def actualizar(
    sesion: AsyncSession, actor: Usuario, id_cliente: uuid.UUID, datos: ClienteActualizar, ip: str | None
) -> Cliente:
    if "activo" in datos.model_fields_set and actor.rol != Rol.ADMIN:
        raise ErrorNegocio("ACCESO_DENEGADO", "Solo un administrador puede activar o desactivar clientes.", 403)
    c = await sesion.get(Cliente, id_cliente, with_for_update=True)
    if c is None:
        raise _no_encontrado()
    campos = sorted(datos.model_fields_set)
    for campo in campos:
        valor = getattr(datos, campo)
        if campo in {"razon_social", "activo"} and valor is None:
            raise ErrorNegocio("VALOR_REQUERIDO", f"{campo} no puede ser nulo.", 422)
        setattr(c, campo, valor)
    c.actualizado_en = func.now()
    registrar(
        sesion,
        accion="cliente_actualizado",
        entidad="cliente",
        id_usuario=actor.id_usuario,
        id_entidad=str(id_cliente),
        ip=ip,
        detalle={"campos": campos},
    )
    await sesion.commit()
    await sesion.refresh(c)
    return c
