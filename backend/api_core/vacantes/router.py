import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api_core.core.errores import ErrorNegocio, ErrorRespuesta
from api_core.identidad.dependencias import IP, Cfg, Sesion, UsuarioActual, requiere_rol
from api_core.identidad.modelos import Rol, Usuario
from api_core.vacantes import difusion, servicio
from api_core.vacantes.esquemas import (
    CerrarVacante,
    EstadoVacante,
    PaginaVacantes,
    VacanteActualizar,
    VacanteCrear,
    VacanteSalida,
)

_ERR = {"model": ErrorRespuesta}
router = APIRouter(prefix="/vacantes", tags=["Vacantes"])
GestionaVacantes = Annotated[Usuario, Depends(requiere_rol(Rol.ADMIN, Rol.RECLUTADOR))]


@router.post(
    "",
    response_model=VacanteSalida,
    status_code=201,
    responses={403: _ERR, 404: _ERR, 409: _ERR, 422: _ERR},
    summary="Crea una vacante en borrador (PN-01)",
)
async def crear_vacante(datos: VacanteCrear, actor: GestionaVacantes, sesion: Sesion, ip: IP) -> VacanteSalida:
    return await servicio.crear(sesion, actor, datos, ip)


@router.get(
    "",
    response_model=PaginaVacantes,
    responses={401: _ERR, 422: _ERR},
    summary="Lista las vacantes visibles para el usuario",
)
async def listar_vacantes(
    actor: UsuarioActual,
    sesion: Sesion,
    estado: EstadoVacante | None = None,
    id_cliente: uuid.UUID | None = None,
    id_reclutador: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Busca en el cargo")] = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(max_length=300)] = None,
) -> PaginaVacantes:
    items, siguiente = await servicio.listar(
        sesion,
        actor,
        estado=estado,
        id_cliente=id_cliente,
        id_reclutador=id_reclutador,
        q=q,
        limite=limite,
        cursor=cursor,
    )
    return PaginaVacantes(items=items, siguiente_cursor=siguiente)


@router.get(
    "/{id_vacante}", response_model=VacanteSalida, responses={401: _ERR, 404: _ERR}, summary="Detalle de una vacante"
)
async def obtener_vacante(id_vacante: uuid.UUID, actor: UsuarioActual, sesion: Sesion) -> VacanteSalida:
    return await servicio.obtener(sesion, actor, id_vacante)


@router.patch(
    "/{id_vacante}",
    response_model=VacanteSalida,
    responses={403: _ERR, 404: _ERR, 409: _ERR, 422: _ERR},
    summary="Edita una vacante (exige `version`; reasignar reclutador: solo admin)",
)
async def actualizar_vacante(
    id_vacante: uuid.UUID, datos: VacanteActualizar, actor: GestionaVacantes, sesion: Sesion, ip: IP
) -> VacanteSalida:
    return await servicio.actualizar(sesion, actor, id_vacante, datos, ip)


@router.post(
    "/{id_vacante}/publicar",
    response_model=VacanteSalida,
    responses={404: _ERR, 409: _ERR, 422: _ERR},
    summary="borrador -> publicada (valida datos obligatorios). La difusion en portales es SV-02 (Etapa 3)",
)
async def publicar_vacante(id_vacante: uuid.UUID, actor: GestionaVacantes, sesion: Sesion, ip: IP) -> VacanteSalida:
    return await servicio.publicar(sesion, actor, id_vacante, ip)


@router.post(
    "/{id_vacante}/retirar",
    response_model=VacanteSalida,
    responses={404: _ERR, 409: _ERR},
    summary="publicada -> borrador (solo sin postulaciones)",
)
async def retirar_vacante(id_vacante: uuid.UUID, actor: GestionaVacantes, sesion: Sesion, ip: IP) -> VacanteSalida:
    return await servicio.retirar(sesion, actor, id_vacante, ip)


@router.post(
    "/{id_vacante}/cerrar",
    response_model=VacanteSalida,
    responses={404: _ERR, 409: _ERR, 422: _ERR},
    summary="Cierra la vacante con motivo (SV-05 ampliara esta operacion en la Etapa 4)",
)
async def cerrar_vacante(
    id_vacante: uuid.UUID, datos: CerrarVacante, actor: GestionaVacantes, sesion: Sesion, ip: IP
) -> VacanteSalida:
    return await servicio.cerrar(sesion, actor, id_vacante, datos.motivo, ip)


@router.post(
    "/{id_vacante}/difusion-demo",
    response_model=difusion.ReciboDifusion,
    responses={403: _ERR, 404: _ERR, 409: _ERR, 502: _ERR},
    summary="Simula la difusión mediante un adaptador SOAP independiente (solo desarrollo)",
)
async def difundir_demo(
    id_vacante: uuid.UUID, actor: GestionaVacantes, sesion: Sesion, cfg: Cfg
) -> difusion.ReciboDifusion:
    if cfg.entorno != "desarrollo" or not cfg.soap_demo_url:
        raise ErrorNegocio("DEMO_DESHABILITADA", "La integración de demostración está deshabilitada.", 404)
    vacante = await servicio.obtener(sesion, actor, id_vacante)
    if vacante.estado not in {"publicada", "en_proceso"}:
        raise ErrorNegocio("VACANTE_NO_PUBLICADA", "Publica la vacante antes de simular su difusión.", 409)
    return await difusion.enviar(cfg.soap_demo_url, vacante)
