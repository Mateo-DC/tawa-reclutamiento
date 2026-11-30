import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from api_core.core.auditoria import registrar
from api_core.core.errores import ErrorNegocio, ErrorRespuesta
from api_core.identidad.dependencias import IP, Sesion, UsuarioActual, requiere_rol
from api_core.identidad.modelos import Rol, Usuario
from api_core.postulaciones import archivos, servicio
from api_core.postulaciones.esquemas import (
    CambioEstadoPostulacion,
    DniRevelado,
    EstadoPostulacion,
    EstadoPostulacionSalida,
    PaginaPostulaciones,
    PortalActualizar,
    PortalCrear,
    PortalSalida,
    ResultadoImportacion,
)
from api_core.postulaciones.modelos import PortalOrigen

_ERR = {"model": ErrorRespuesta}
router = APIRouter(prefix="/postulaciones", tags=["Postulaciones"])
router_candidatos = APIRouter(prefix="/candidatos", tags=["Candidatos"])
router_portales = APIRouter(prefix="/portales", tags=["Portales"])
Gestiona = Annotated[Usuario, Depends(requiere_rol(Rol.ADMIN, Rol.RECLUTADOR))]
SoloAdmin = Annotated[Usuario, Depends(requiere_rol(Rol.ADMIN))]

PLANTILLA_CSV = (
    "dni,nombre_completo,correo,telefono,fecha_postulacion,cargo_postulado,ciudad,expectativa_salarial,"
    "educacion,experiencia_anios\r\n"
    "12345678,Persona de Ejemplo,ejemplo@correo.pe,999888777,2026-01-15,Analista,Lima,4500,Universitaria,3\r\n"
)


@router.get("/plantilla", summary="Plantilla CSV de importacion (datos ficticios)", responses={401: _ERR})
async def plantilla(_: Gestiona) -> Response:
    return Response(
        PLANTILLA_CSV,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="plantilla-postulaciones.csv"'},
    )


@router.post(
    "/importar",
    response_model=ResultadoImportacion,
    responses={403: _ERR, 404: _ERR, 409: _ERR, 413: _ERR, 415: _ERR, 422: _ERR},
    summary="Importa postulaciones desde CSV/XLSX (maximo 5 MB y 5 000 filas)",
)
async def importar(
    actor: Gestiona,
    sesion: Sesion,
    ip: IP,
    archivo: Annotated[UploadFile, File(description="Archivo .csv o .xlsx")],
    id_vacante: Annotated[uuid.UUID, Form()],
    id_portal: Annotated[int, Form(ge=1)],
    simular: Annotated[bool, Form(description="true: valida y reporta sin guardar nada")] = False,
) -> ResultadoImportacion:
    contenido = await archivo.read(archivos.MAX_BYTES + 1)
    if len(contenido) > archivos.MAX_BYTES:
        raise ErrorNegocio("ARCHIVO_DEMASIADO_GRANDE", "El archivo supera el maximo de 5 MB.", 413)
    return await servicio.importar(sesion, actor, id_vacante, id_portal, archivo.filename or "", contenido, simular, ip)


@router.get(
    "",
    response_model=PaginaPostulaciones,
    responses={403: _ERR, 404: _ERR, 422: _ERR},
    summary="Postulaciones de una vacante (datos personales enmascarados)",
)
async def listar_postulaciones(
    actor: Gestiona,
    sesion: Sesion,
    id_vacante: uuid.UUID,
    estado: EstadoPostulacion | None = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
) -> PaginaPostulaciones:
    items, siguiente = await servicio.listar(sesion, actor, id_vacante, estado, limite, cursor)
    return PaginaPostulaciones(items=items, siguiente_cursor=siguiente)


@router.patch(
    "/{id_vacante}/{id_postulacion}/estado",
    response_model=EstadoPostulacionSalida,
    responses={403: _ERR, 404: _ERR, 409: _ERR, 422: _ERR},
    summary="Avanza o descarta una postulación de una vacante en proceso",
)
async def cambiar_estado(
    id_vacante: uuid.UUID,
    id_postulacion: uuid.UUID,
    datos: CambioEstadoPostulacion,
    actor: Gestiona,
    sesion: Sesion,
    ip: IP,
) -> EstadoPostulacionSalida:
    return await servicio.cambiar_estado(sesion, actor, id_vacante, id_postulacion, datos, ip)


@router_candidatos.get(
    "/{id_candidato}/dni",
    response_model=DniRevelado,
    responses={403: _ERR, 404: _ERR},
    summary="Revela el DNI completo (queda auditado)",
)
async def revelar_dni(id_candidato: uuid.UUID, actor: Gestiona, sesion: Sesion, ip: IP) -> DniRevelado:
    return DniRevelado(dni=await servicio.revelar_dni(sesion, actor, id_candidato, ip))


@router_portales.get("", response_model=list[PortalSalida], responses={401: _ERR}, summary="Catalogo de portales")
async def listar_portales(_: UsuarioActual, sesion: Sesion, incluir_inactivos: bool = False) -> list[PortalOrigen]:
    q = select(PortalOrigen).order_by(PortalOrigen.nombre)
    if not incluir_inactivos:
        q = q.where(PortalOrigen.activo.is_(True))
    return list((await sesion.execute(q)).scalars())


@router_portales.post(
    "",
    response_model=PortalSalida,
    status_code=201,
    responses={403: _ERR, 409: _ERR},
    summary="Agrega un portal (admin)",
)
async def crear_portal(datos: PortalCrear, admin: SoloAdmin, sesion: Sesion, ip: IP) -> PortalOrigen:
    p = PortalOrigen(nombre=datos.nombre, tipo=datos.tipo)
    sesion.add(p)
    try:
        await sesion.flush()
    except IntegrityError:
        await sesion.rollback()
        raise ErrorNegocio("PORTAL_EXISTENTE", "Ya existe un portal con ese nombre.", 409) from None
    registrar(
        sesion,
        accion="portal_creado",
        entidad="portal_origen",
        id_usuario=admin.id_usuario,
        id_entidad=str(p.id_portal),
        ip=ip,
    )
    await sesion.commit()
    return p


@router_portales.patch(
    "/{id_portal}",
    response_model=PortalSalida,
    responses={403: _ERR, 404: _ERR, 409: _ERR},
    summary="Renombra o activa/desactiva un portal (admin)",
)
async def actualizar_portal(
    id_portal: int, datos: PortalActualizar, admin: SoloAdmin, sesion: Sesion, ip: IP
) -> PortalOrigen:
    p = await sesion.get(PortalOrigen, id_portal)
    if p is None:
        raise ErrorNegocio("PORTAL_NO_ENCONTRADO", "Portal no encontrado.", 404)
    campos = sorted(datos.model_fields_set)
    for c in campos:
        if getattr(datos, c) is None:
            raise ErrorNegocio("VALOR_REQUERIDO", f"{c} no puede ser nulo.", 422)
        setattr(p, c, getattr(datos, c))
    registrar(
        sesion,
        accion="portal_actualizado",
        entidad="portal_origen",
        id_usuario=admin.id_usuario,
        id_entidad=str(id_portal),
        ip=ip,
        detalle={"campos": campos},
    )
    try:
        await sesion.commit()
    except IntegrityError:
        await sesion.rollback()
        raise ErrorNegocio("PORTAL_EXISTENTE", "Ya existe un portal con ese nombre.", 409) from None
    return p
