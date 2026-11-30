import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api_core.clientes import servicio
from api_core.clientes.esquemas import ClienteActualizar, ClienteCrear, ClienteSalida, PaginaClientes
from api_core.clientes.modelos import Cliente
from api_core.core.errores import ErrorRespuesta
from api_core.identidad.dependencias import IP, Sesion, UsuarioActual, requiere_rol
from api_core.identidad.modelos import Rol, Usuario

_ERR = {"model": ErrorRespuesta}
router = APIRouter(prefix="/clientes", tags=["Clientes"])
GestionaClientes = Annotated[Usuario, Depends(requiere_rol(Rol.ADMIN, Rol.RECLUTADOR))]


@router.post(
    "",
    response_model=ClienteSalida,
    status_code=201,
    responses={403: _ERR, 409: _ERR, 422: _ERR},
    summary="Registra un cliente (admin, reclutador)",
)
async def crear_cliente(datos: ClienteCrear, actor: GestionaClientes, sesion: Sesion, ip: IP) -> Cliente:
    return await servicio.crear(sesion, actor, datos, ip)


@router.get(
    "", response_model=PaginaClientes, responses={401: _ERR}, summary="Lista clientes (el rol cliente solo ve el suyo)"
)
async def listar_clientes(
    actor: UsuarioActual,
    sesion: Sesion,
    q: Annotated[str | None, Query(max_length=100, description="Busca en la razon social")] = None,
    activo: bool | None = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
) -> PaginaClientes:
    filas, siguiente = await servicio.listar(sesion, actor, q, activo, limite, cursor)
    return PaginaClientes(items=[ClienteSalida.model_validate(f) for f in filas], siguiente_cursor=siguiente)


@router.get(
    "/{id_cliente}", response_model=ClienteSalida, responses={401: _ERR, 404: _ERR}, summary="Detalle de un cliente"
)
async def obtener_cliente(id_cliente: uuid.UUID, actor: UsuarioActual, sesion: Sesion) -> Cliente:
    return await servicio.obtener(sesion, actor, id_cliente)


@router.patch(
    "/{id_cliente}",
    response_model=ClienteSalida,
    responses={403: _ERR, 404: _ERR, 422: _ERR},
    summary="Actualiza un cliente (activar/desactivar: solo admin)",
)
async def actualizar_cliente(
    id_cliente: uuid.UUID, datos: ClienteActualizar, actor: GestionaClientes, sesion: Sesion, ip: IP
) -> Cliente:
    return await servicio.actualizar(sesion, actor, id_cliente, datos, ip)
