"""Comandos de arranque. Uso: python -m api_core.identidad.cli crear-admin

Lee TAWA_ADMIN_CORREO y TAWA_ADMIN_CLAVE del entorno (sin contrasenas por defecto en el repositorio).
Es idempotente: si el correo ya existe, no hace nada. El MFA se enrola en el primer login.
"""

import asyncio
import os
import sys

from sqlalchemy import select

from api_core.core import db, seguridad
from api_core.core.auditoria import registrar
from api_core.identidad.modelos import Rol, Usuario
from api_core.identidad.politica_clave import validar_clave
from api_core.identidad.servicio import normalizar_correo


async def crear_admin(correo: str, clave: str) -> str:
    correo = normalizar_correo(correo)
    problemas = validar_clave(clave, correo)
    if problemas:
        raise SystemExit("Clave no permitida: " + " ".join(problemas))
    gen = db.obtener_sesion()
    sesion = await anext(gen)
    try:
        if (await sesion.execute(select(Usuario.id_usuario).where(Usuario.correo == correo))).first():
            return "existente"
        u = Usuario(correo=correo, hash_clave=seguridad.hashear_clave(clave), rol=Rol.ADMIN)
        sesion.add(u)
        await sesion.flush()
        registrar(
            sesion,
            accion="admin_inicial_creado",
            entidad="usuario",
            id_usuario=u.id_usuario,
            id_entidad=str(u.id_usuario),
            detalle={"origen": "cli"},
        )
        await sesion.commit()
        return "creado"
    finally:
        await gen.aclose()
        await db.cerrar_motor()


def main(argv: list[str]) -> int:
    if argv[1:] != ["crear-admin"]:
        print("Uso: python -m api_core.identidad.cli crear-admin", file=sys.stderr)
        return 2
    correo, clave = os.environ.get("TAWA_ADMIN_CORREO"), os.environ.get("TAWA_ADMIN_CLAVE")
    if not correo or not clave:
        print("Defina TAWA_ADMIN_CORREO y TAWA_ADMIN_CLAVE.", file=sys.stderr)
        return 2
    print(f"Administrador {asyncio.run(crear_admin(correo, clave))}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
