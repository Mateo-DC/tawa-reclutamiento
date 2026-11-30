"""Carga explícita de un escenario ficticio en la BD de desarrollo."""

import asyncio
import os
import secrets
import sys
import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api_core.clientes.modelos import Cliente
from api_core.core.auditoria import registrar
from api_core.core.config import obtener_configuracion
from api_core.core.db import cerrar_motor, obtener_motor
from api_core.core.errores import ErrorNegocio
from api_core.core.seguridad import hashear_clave
from api_core.core.validaciones import digito_verificador_ruc
from api_core.identidad.modelos import Reclutador, Rol, Usuario
from api_core.identidad.politica_clave import validar_clave
from api_core.postulaciones import servicio as postulaciones
from api_core.postulaciones.modelos import PortalOrigen
from api_core.vacantes import servicio as vacantes
from api_core.vacantes.modelos import Vacante

_ESPACIO = uuid.UUID("dae85c32-3214-432b-9a57-3577d4ad25c7")
_CSV = (
    b"dni,nombre_completo,correo\n"
    b"99007831,Persona Demo Quispe,perfil-01@example.org\n"
    b"99007832,Persona Demo Salazar,perfil-02@example.org\n"
    b"99007833,Persona Demo Vargas,perfil-03@example.org\n"
)


@dataclass(frozen=True)
class CuentaDemo:
    nombre: str
    rol: Rol
    empresa: str | None = None

    @property
    def correo(self) -> str:
        return self.nombre.replace("_", "-").lower() + "@demo.example.org"

    @property
    def variable(self) -> str:
        return f"TAWA_DEMO_{self.nombre}_CLAVE"


CUENTAS = (
    CuentaDemo("ADMIN", Rol.ADMIN),
    CuentaDemo("RECLUTADOR_A", Rol.RECLUTADOR),
    CuentaDemo("RECLUTADOR_B", Rol.RECLUTADOR),
    CuentaDemo("CLIENTE_A", Rol.CLIENTE, "a"),
    CuentaDemo("CLIENTE_B", Rol.CLIENTE, "b"),
)


def id_demo(tipo: str, nombre: str) -> uuid.UUID:
    return uuid.uuid5(_ESPACIO, f"{tipo}:{nombre}")


async def _cuentas(sesion: AsyncSession) -> list[tuple[CuentaDemo, str | None]]:
    resultado: list[tuple[CuentaDemo, str | None]] = []
    for cuenta in CUENTAS:
        identificador = id_demo("usuario", cuenta.nombre)
        if await sesion.get(Usuario, identificador):
            resultado.append((cuenta, None))
            continue
        if await sesion.scalar(select(Usuario.id_usuario).where(Usuario.correo == cuenta.correo)):
            raise ValueError(f"Ya existe una cuenta ajena al escenario con correo {cuenta.correo}.")
        clave = os.environ.get(cuenta.variable) or secrets.token_urlsafe(24)
        problemas = validar_clave(clave, cuenta.correo)
        if clave != clave.strip():
            problemas.append("La clave no puede empezar ni terminar con espacios.")
        if problemas:
            raise ValueError(f"{cuenta.variable}: {' '.join(problemas)}")
        usuario = Usuario(
            id_usuario=identificador,
            correo=cuenta.correo,
            hash_clave=await asyncio.to_thread(hashear_clave, clave),
            rol=cuenta.rol,
            id_cliente=id_demo("cliente", cuenta.empresa) if cuenta.empresa else None,
        )
        if cuenta.rol == Rol.RECLUTADOR:
            usuario.reclutador = Reclutador(
                id_reclutador=id_demo("reclutador", cuenta.nombre),
                nombres=f"Reclutador de demo {cuenta.nombre[-1]}",
            )
        sesion.add(usuario)
        resultado.append((cuenta, clave))
    await sesion.flush()
    return resultado


async def _vacantes(sesion: AsyncSession, admin: Usuario) -> int:
    escenarios = (
        ("a", "borrador", "Analista de operaciones"),
        ("a", "en_proceso", "Especialista de datos"),
        ("b", "publicada", "Coordinación de soporte"),
        ("b", "cerrada", "Asistencia de proyectos"),
    )
    nuevas = 0
    for empresa, estado, cargo in escenarios:
        uid = id_demo("vacante", estado)
        if await sesion.get(Vacante, uid):
            continue
        sesion.add(
            Vacante(
                id_vacante=uid,
                id_cliente=id_demo("cliente", empresa),
                id_reclutador=id_demo("reclutador", f"RECLUTADOR_{empresa.upper()}"),
                cargo=f"[Demo] {cargo}",
                ubicacion="Lima",
                descripcion="Vacante ficticia para probar el flujo de reclutamiento del portal.",
                numero_posiciones=2,
            )
        )
        await sesion.flush()
        if estado in {"publicada", "en_proceso"}:
            await vacantes.publicar(sesion, admin, uid, None)
        if estado == "en_proceso":
            portal = await sesion.scalar(
                select(PortalOrigen).where(PortalOrigen.nombre == "Carga manual", PortalOrigen.activo.is_(True))
            )
            if portal is None:
                raise ValueError("Activa el portal «Carga manual» antes de sembrar las postulaciones demo.")
            importacion = await postulaciones.importar(
                sesion, admin, uid, portal.id_portal, "semilla-demo.csv", _CSV, False, None
            )
            if importacion.postulaciones_creadas != 3 or importacion.candidatos_nuevos != 3:
                raise ValueError("Los candidatos de prueba colisionan con datos existentes; se canceló la carga.")
        if estado == "cerrada":
            await vacantes.cerrar(sesion, admin, uid, "Cierre ficticio del escenario de prueba.", None)
        nuevas += 1
    return nuevas


async def sembrar() -> list[tuple[CuentaDemo, str | None]]:
    if obtener_configuracion().entorno != "desarrollo":
        raise ValueError("La carga demo solo está habilitada en TAWA_ENTORNO=desarrollo.")
    async with (
        obtener_motor().begin() as conexion,
        AsyncSession(bind=conexion, expire_on_commit=False, join_transaction_mode="create_savepoint") as sesion,
    ):
        # Los commits de servicios liberan savepoints. La transacción externa conserva la carga atómica.
        await conexion.execute(text("SELECT pg_advisory_xact_lock(886257930431)"))
        for empresa, nombre, base in (
            ("a", "Demo Horizonte", "2099078531"),
            ("b", "Demo Vértice", "2099078532"),
        ):
            uid = id_demo("cliente", empresa)
            if not await sesion.get(Cliente, uid):
                sesion.add(Cliente(id_cliente=uid, razon_social=nombre, ruc=base + digito_verificador_ruc(base)))
        await sesion.flush()
        cuentas = await _cuentas(sesion)
        admin = await sesion.get_one(Usuario, id_demo("usuario", "ADMIN"))
        nuevas = await _vacantes(sesion, admin)
        if nuevas or any(clave is not None for _, clave in cuentas):
            registrar(
                sesion,
                accion="escenario_demo_sembrado",
                entidad="demo",
                id_usuario=admin.id_usuario,
                detalle={"vacantes_nuevas": nuevas, "cuentas_nuevas": sum(clave is not None for _, clave in cuentas)},
            )
        await sesion.commit()
    return cuentas


async def main() -> int:
    try:
        cuentas = await sembrar()
    except (ValueError, ErrorNegocio) as error:
        print(f"Carga demo cancelada. {error}", file=sys.stderr)
        return 1
    except IntegrityError:
        print("Carga demo cancelada. Hay un conflicto con datos existentes.", file=sys.stderr)
        return 1
    finally:
        await cerrar_motor()
    for cuenta, clave in cuentas:
        if clave is None:
            print(f"{cuenta.rol:12} {cuenta.correo:39} cuenta existente")
        elif os.environ.get(cuenta.variable):
            print(f"{cuenta.rol:12} {cuenta.correo:39} clave configurada en {cuenta.variable}")
        else:
            print(f"{cuenta.rol:12} {cuenta.correo:39} clave inicial: {clave}")
    print("El administrador enrola TOTP al iniciar sesión por primera vez.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
