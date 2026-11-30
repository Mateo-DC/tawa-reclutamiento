"""Importacion de postulaciones (RF-03, parcial) y lectura. Reglas de datos personales (RNF-04):
- DNI y correo se cifran (AES-256-GCM con AAD = id del candidato) y se buscan por indice ciego (HMAC).
- Un candidato existente (DNI exacto) se REUTILIZA sin modificarlo; nunca se fusiona ni se elimina nada.
- Un correo que ya pertenece a OTRO candidato no se resuelve solo: la fila se reporta para revision manual
  (la cola de revision llega en la Etapa 3).
- payload_origen solo guarda columnas no personales + sha256 del archivo y numero de fila.
- Los errores devueltos no incluyen valores de las filas.
"""

import hashlib
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api_core.core import cifrado
from api_core.core.auditoria import registrar
from api_core.core.errores import ErrorNegocio
from api_core.core.indice_ciego import indice
from api_core.core.paginacion import codificar_cursor, decodificar_cursor
from api_core.identidad.modelos import Reclutador, Rol, Usuario
from api_core.identidad.perfil import id_reclutador_de
from api_core.postulaciones import archivos, formatos
from api_core.postulaciones.esquemas import (
    CambioEstadoPostulacion,
    CandidatoResumen,
    ErrorFila,
    EstadoPostulacion,
    EstadoPostulacionSalida,
    PostulacionSalida,
    ResultadoImportacion,
)
from api_core.postulaciones.modelos import Candidato, PortalOrigen, Postulacion
from api_core.postulaciones.validacion import FilaImportable, ResultadoFila, validar_fila
from api_core.vacantes import servicio as vacantes
from api_core.vacantes.modelos import Vacante

MAX_ERRORES_DEVUELTOS = 200
LOTE_CONSULTA = 1000


def aad_dni(id_candidato: uuid.UUID) -> bytes:
    return f"candidato:dni:{id_candidato}".encode()


def aad_correo(id_candidato: uuid.UUID) -> bytes:
    return f"candidato:correo:{id_candidato}".encode()


def enmascarar_dni(dni: str) -> str:
    return "*" * 5 + dni[-3:]


def dni_de(c: Candidato) -> str:
    return cifrado.descifrar(c.dni_cifrado, aad_dni(c.id_candidato)).decode()


def _preparar(nombre: str, contenido: bytes, portal: str) -> tuple[list[ResultadoFila], list[str]]:
    """Trabajo de CPU (lectura + validacion): se ejecuta en un hilo para no bloquear el bucle de eventos."""
    arch = archivos.leer(nombre, contenido)
    try:
        mapa, ignoradas = formatos.mapear(arch.encabezados, portal)
    except formatos.ColumnasFaltantesError as e:
        raise ErrorNegocio(
            "COLUMNAS_FALTANTES",
            "Faltan columnas obligatorias en el archivo.",
            422,
            {"faltantes": e.faltantes, "encabezados_recibidos": arch.encabezados},
        ) from None
    return [validar_fila(n, valores, mapa) for n, valores in arch.filas], ignoradas


async def _existentes(sesion: AsyncSession, columna: Any, indices: list[str]) -> dict[str, tuple[uuid.UUID, str]]:
    """indice -> (id_candidato, dni_indice) para los candidatos ya registrados."""
    res: dict[str, tuple[uuid.UUID, str]] = {}
    for i in range(0, len(indices), LOTE_CONSULTA):
        lote = indices[i : i + LOTE_CONSULTA]
        q = select(columna, Candidato.id_candidato, Candidato.dni_indice).where(columna.in_(lote))
        for idx, idc, dni_idx in (await sesion.execute(q)).all():
            res[idx] = (idc, dni_idx)
    return res


async def importar(
    sesion: AsyncSession,
    actor: Usuario,
    id_vacante: uuid.UUID,
    id_portal: int,
    nombre_archivo: str,
    contenido: bytes,
    simular: bool,
    ip: str | None,
) -> ResultadoImportacion:
    vac = await vacantes.cargar(sesion, actor, id_vacante, bloquear=True)  # 404 si no es suya; serializa importaciones
    if vac.estado not in ("publicada", "en_proceso"):
        raise ErrorNegocio(
            "VACANTE_NO_ACEPTA_POSTULACIONES",
            "Solo se importan postulaciones a vacantes publicadas o en proceso.",
            409,
            {"estado_actual": vac.estado},
        )
    portal = await sesion.get(PortalOrigen, id_portal)
    if portal is None or not portal.activo:
        raise ErrorNegocio("PORTAL_NO_VALIDO", "El portal indicado no existe o esta inactivo.", 422)

    sha = hashlib.sha256(contenido).hexdigest()
    resultados, ignoradas = await run_in_threadpool(_preparar, nombre_archivo, contenido, portal.nombre)

    validas = [r for r in resultados if r.datos is not None]
    idx_dni = {r.datos.dni: indice("dni", r.datos.dni) for r in validas if r.datos}
    idx_correo = {r.datos.correo: indice("correo", r.datos.correo) for r in validas if r.datos and r.datos.correo}
    por_dni = await _existentes(sesion, Candidato.dni_indice, list(idx_dni.values()))
    por_correo = await _existentes(sesion, Candidato.correo_indice, list(idx_correo.values()))
    ya_postulados_ids: set[uuid.UUID] = set()
    ids_existentes = [v[0] for v in por_dni.values()]
    for i in range(0, len(ids_existentes), LOTE_CONSULTA):
        q = select(Postulacion.id_candidato).where(
            Postulacion.id_vacante == id_vacante, Postulacion.id_candidato.in_(ids_existentes[i : i + LOTE_CONSULTA])
        )
        ya_postulados_ids |= set((await sesion.execute(q)).scalars())

    errores: list[ErrorFila] = []
    advert: Counter[str] = Counter()
    vistos_dni: set[str] = set()
    correo_a_dni: dict[str, str] = {}  # correo del archivo -> dni (detecta el mismo correo con DNI distintos)
    nuevos: list[tuple[FilaImportable, uuid.UUID]] = []
    postular: list[tuple[FilaImportable, uuid.UUID]] = []
    contadores: Counter[str] = Counter()

    for r in resultados:
        if r.datos is None:
            contadores["error"] += 1
            errores += [ErrorFila(fila=r.fila, codigo=c, mensaje=m) for c, m in r.errores]
            continue
        d = r.datos
        advert.update(r.advertencias)
        if d.dni in vistos_dni:
            contadores["dup_archivo"] += 1
            errores.append(
                ErrorFila(
                    fila=d.fila,
                    codigo="DNI_DUPLICADO_EN_ARCHIVO",
                    mensaje=f"Fila {d.fila}: el DNI ya aparece antes en el archivo; se omite.",
                )
            )
            continue
        vistos_dni.add(d.dni)
        existente = por_dni.get(idx_dni[d.dni])
        if existente is not None:
            contadores["existente"] += 1
            if existente[0] in ya_postulados_ids:
                contadores["ya_postulado"] += 1
                continue
            postular.append((d, existente[0]))
            continue
        if d.correo:
            ic = idx_correo[d.correo]
            dueno = por_correo.get(ic)
            if (dueno is not None and dueno[1] != idx_dni[d.dni]) or correo_a_dni.get(ic, d.dni) != d.dni:
                contadores["error"] += 1
                errores.append(
                    ErrorFila(
                        fila=d.fila,
                        codigo="CORREO_DE_OTRO_CANDIDATO",
                        mensaje=f"Fila {d.fila}: el correo ya pertenece a otro candidato; requiere revision manual.",
                    )
                )
                continue
            correo_a_dni[ic] = d.dni
        nuevo_id = uuid.uuid4()
        nuevos.append((d, nuevo_id))
        postular.append((d, nuevo_id))
        contadores["nuevo"] += 1

    estado_final = vac.estado
    if not simular:
        ahora = datetime.now(UTC)
        sesion.add_all(
            Candidato(
                id_candidato=idc,
                nombre_completo=d.nombre,
                telefono=d.telefono,
                dni_cifrado=cifrado.cifrar(d.dni.encode(), aad_dni(idc)),
                dni_indice=idx_dni[d.dni],
                correo_cifrado=cifrado.cifrar(d.correo.encode(), aad_correo(idc)) if d.correo else None,
                correo_indice=idx_correo[d.correo] if d.correo else None,
            )
            for d, idc in nuevos
        )
        try:
            await sesion.flush()  # candidatos antes que postulaciones (FK)
            sesion.add_all(
                Postulacion(
                    id_vacante=id_vacante,
                    id_candidato=idc,
                    id_portal=id_portal,
                    estado="recibida",
                    fecha=d.fecha or ahora,
                    payload_origen={"origen": "importacion", "archivo_sha256": sha, "fila": d.fila, "campos": d.extras},
                )
                for d, idc in postular
            )
            await sesion.flush()
        except IntegrityError:
            await sesion.rollback()
            raise ErrorNegocio(
                "IMPORTACION_CONCURRENTE",
                "Otro proceso registro los mismos candidatos al mismo tiempo. Reintente.",
                409,
            ) from None
        if postular and vac.estado == "publicada":  # la primera postulacion abre el proceso (PN-01)
            vac.estado = "en_proceso"
            vacantes._tocar(vac)
            estado_final = "en_proceso"
            registrar(
                sesion,
                accion="vacante_en_proceso",
                entidad="vacante",
                id_usuario=actor.id_usuario,
                id_entidad=str(id_vacante),
                ip=ip,
                detalle={"de": "publicada", "a": "en_proceso"},
            )
    resumen = {
        "archivo_sha256": sha,
        "portal": id_portal,
        "filas": len(resultados),
        "candidatos_nuevos": contadores["nuevo"],
        "candidatos_existentes": contadores["existente"],
        "postulaciones": len(postular),
        "ya_postulados": contadores["ya_postulado"],
        "duplicados_en_archivo": contadores["dup_archivo"],
        "con_error": contadores["error"],
    }
    registrar(
        sesion,
        accion="postulaciones_simuladas" if simular else "postulaciones_importadas",
        entidad="vacante",
        id_usuario=actor.id_usuario,
        id_entidad=str(id_vacante),
        ip=ip,
        detalle=resumen,
    )
    await sesion.commit()

    return ResultadoImportacion(
        simulacion=simular,
        archivo_sha256=sha,
        filas_leidas=len(resultados),
        candidatos_nuevos=contadores["nuevo"],
        candidatos_existentes=contadores["existente"],
        postulaciones_creadas=len(postular),
        ya_postulados=contadores["ya_postulado"],
        duplicados_en_archivo=contadores["dup_archivo"],
        filas_con_error=contadores["error"],
        errores=errores[:MAX_ERRORES_DEVUELTOS],
        errores_truncados=len(errores) > MAX_ERRORES_DEVUELTOS,
        advertencias=dict(advert),
        columnas_ignoradas=ignoradas,
        estado_vacante=estado_final,
    )


async def listar(
    sesion: AsyncSession, actor: Usuario, id_vacante: uuid.UUID, estado: str | None, limite: int, cursor: str | None
) -> tuple[list[PostulacionSalida], str | None]:
    await vacantes.cargar(sesion, actor, id_vacante)  # 404 si no puede ver la vacante
    q = (
        select(Postulacion, Candidato, PortalOrigen.nombre)
        .join(Candidato, Candidato.id_candidato == Postulacion.id_candidato)
        .join(PortalOrigen, PortalOrigen.id_portal == Postulacion.id_portal)
        .where(Postulacion.id_vacante == id_vacante)
        .order_by(Postulacion.fecha.desc(), Postulacion.id_postulacion.desc())
    )
    if estado:
        q = q.where(Postulacion.estado == estado)
    if cursor:
        c = decodificar_cursor(cursor, {"f", "i"})
        try:
            pos = (datetime.fromisoformat(str(c["f"])), uuid.UUID(str(c["i"])))
        except ValueError:
            raise ErrorNegocio("CURSOR_INVALIDO", "El cursor de paginacion no es valido.", 422) from None
        q = q.where(tuple_(Postulacion.fecha, Postulacion.id_postulacion) < tuple_(*pos))
    filas = list((await sesion.execute(q.limit(limite + 1))).all())
    siguiente = None
    if len(filas) > limite:
        p = filas[limite - 1][0]
        siguiente = codificar_cursor({"f": p.fecha.isoformat(), "i": str(p.id_postulacion)})
    items = [
        PostulacionSalida(
            id_postulacion=p.id_postulacion,
            id_vacante=p.id_vacante,
            portal=portal,
            estado=p.estado,
            fecha=p.fecha,
            candidato=CandidatoResumen(
                id_candidato=c.id_candidato,
                nombre_completo=c.nombre_completo,
                dni_enmascarado=enmascarar_dni(dni_de(c)),
                telefono=c.telefono,
            ),
        )
        for p, c, portal in filas[:limite]
    ]
    return items, siguiente


async def revelar_dni(sesion: AsyncSession, actor: Usuario, id_candidato: uuid.UUID, ip: str | None) -> str:
    """Devuelve el DNI completo y lo AUDITA. Reclutador: solo de candidatos de vacantes que tiene asignadas."""
    c = await sesion.get(Candidato, id_candidato)
    permitido = c is not None
    if c is not None and actor.rol == Rol.RECLUTADOR:
        propio = await id_reclutador_de(sesion, actor)
        permitido = (
            await sesion.execute(
                select(Postulacion.id_postulacion)
                .join(Vacante, Vacante.id_vacante == Postulacion.id_vacante)
                .join(Reclutador, Reclutador.id_reclutador == Vacante.id_reclutador)
                .where(Postulacion.id_candidato == id_candidato, Vacante.id_reclutador == propio)
                .limit(1)
            )
        ).first() is not None
    if c is None or not permitido:
        raise ErrorNegocio("CANDIDATO_NO_ENCONTRADO", "Candidato no encontrado.", 404)
    registrar(
        sesion,
        accion="candidato_dni_revelado",
        entidad="candidato",
        id_usuario=actor.id_usuario,
        id_entidad=str(id_candidato),
        ip=ip,
    )
    await sesion.commit()
    return dni_de(c)


TRANSICIONES: dict[EstadoPostulacion, tuple[EstadoPostulacion, ...]] = {
    "recibida": ("preseleccionada", "descartada"),
    "preseleccionada": ("entrevista", "descartada"),
    "entrevista": ("finalista", "descartada"),
    "finalista": ("seleccionada", "descartada"),
    "seleccionada": (),
    "descartada": (),
}


async def cambiar_estado(
    sesion: AsyncSession,
    actor: Usuario,
    id_vacante: uuid.UUID,
    id_postulacion: uuid.UUID,
    datos: CambioEstadoPostulacion,
    ip: str | None,
) -> EstadoPostulacionSalida:
    vacante = await vacantes.cargar(sesion, actor, id_vacante, bloquear=True)
    postulacion = await sesion.scalar(
        select(Postulacion).where(
            Postulacion.id_vacante == id_vacante,
            Postulacion.id_postulacion == id_postulacion,
        )
    )
    if postulacion is None:
        raise ErrorNegocio("POSTULACION_NO_ENCONTRADA", "No se encontró la postulación.", 404)
    if vacante.estado != "en_proceso":
        raise ErrorNegocio("VACANTE_FUERA_DE_PROCESO", "La vacante debe estar en proceso.", 409)
    if postulacion.estado != datos.estado_actual:
        raise ErrorNegocio("POSTULACION_DESACTUALIZADA", "La postulación cambió. Actualiza el listado.", 409)
    if datos.estado not in TRANSICIONES[datos.estado_actual]:
        raise ErrorNegocio("TRANSICION_POSTULACION_INVALIDA", "El cambio de etapa no está permitido.", 409)
    postulacion.estado = datos.estado
    registrar(
        sesion,
        accion="postulacion_estado_cambiado",
        entidad="postulacion",
        id_usuario=actor.id_usuario,
        id_entidad=str(id_postulacion),
        ip=ip,
        detalle={"estado_anterior": datos.estado_actual, "estado": datos.estado},
    )
    await sesion.commit()
    return EstadoPostulacionSalida(estado=datos.estado)
