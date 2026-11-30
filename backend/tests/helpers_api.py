"""Utilidades compartidas de pruebas de integracion: cliente HTTP con helpers y fixture `api` (BD efimera migrada)."""

import time
import uuid
from dataclasses import dataclass
from typing import Any

import asyncpg
import pytest
from argon2 import PasswordHasher
from httpx import ASGITransport, AsyncClient, Response

from api_core.core import seguridad
from api_core.core.config import obtener_configuracion
from api_core.core.db import cerrar_motor
from api_core.core.validaciones import digito_verificador_ruc
from api_core.identidad import totp
from api_core.main import app
from tests.pg_util import ROL_APP, URL_ADMIN, con_bd

CLAVE = "una-clave-larga-y-unica-9"
CLAVE_ADMIN = "otra clave larga para admin 7"


@dataclass
class Api:
    c: AsyncClient
    url: str

    async def sql(self, consulta: str, *args: Any) -> list[asyncpg.Record]:
        con = await asyncpg.connect(self.url)
        try:
            return await con.fetch(consulta, *args)
        finally:
            await con.close()

    async def crear(self, correo: str, rol: str = "reclutador", clave: str = CLAVE, activo: bool = True) -> uuid.UUID:
        id_cliente = None
        if rol == "cliente":  # un usuario cliente pertenece a una empresa (Etapa 2)
            n = len(await self.sql("SELECT 1 FROM cliente"))
            base = f"2010{n:06d}"
            id_cliente = (
                await self.sql(
                    "INSERT INTO cliente (razon_social, ruc) VALUES ($1,$2) RETURNING id_cliente",
                    f"Empresa {n}",
                    base + digito_verificador_ruc(base),
                )
            )[0]["id_cliente"]
        r = await self.sql(
            "INSERT INTO usuario (correo, hash_clave, rol, activo, id_cliente) VALUES ($1,$2,$3,$4,$5) "
            "RETURNING id_usuario",
            correo,
            seguridad.hashear_clave(clave),
            rol,
            activo,
            id_cliente,
        )
        return r[0]["id_usuario"]

    async def post(self, ruta: str, cuerpo: dict[str, Any] | None = None, token: str | None = None) -> Response:
        cab = {"Authorization": f"Bearer {token}"} if token else {}
        return await self.c.post(f"/api/v1{ruta}", json=cuerpo or {}, headers=cab)

    async def login(self, correo: str, clave: str = CLAVE) -> Response:
        return await self.post("/auth/login", {"correo": correo, "clave": clave})

    async def sesion(self, correo: str, clave: str = CLAVE) -> dict[str, Any]:
        r = await self.login(correo, clave)
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "autenticado"
        return r.json()["tokens"]

    async def admin_con_mfa(self, correo: str = "admin@tawa.pe") -> dict[str, Any]:
        await self.crear(correo, "admin", CLAVE_ADMIN)
        r = (await self.login(correo, CLAVE_ADMIN)).json()
        assert r["estado"] == "mfa_enrolamiento_requerido" and r["tokens"] is None
        enr = (await self.post("/auth/mfa/enrolar", {"token_mfa": r["token_mfa"]})).json()
        act = await self.post(
            "/auth/mfa/activar", {"token_mfa": r["token_mfa"], "codigo": totp.codigo_para(enr["secreto"], time.time())}
        )
        assert act.status_code == 200, act.text
        d = act.json()
        return {
            "correo": correo,
            "secreto": enr["secreto"],
            "tokens": d["tokens"],
            "codigos": d["codigos_recuperacion"],
        }

    async def login_admin(self, adm: dict[str, Any]) -> Response:
        await self.sql("UPDATE usuario SET mfa_ultimo_paso = 0 WHERE correo = $1", adm["correo"])
        r = (await self.login(adm["correo"], CLAVE_ADMIN)).json()
        assert r["estado"] == "mfa_requerido"
        return await self.post(
            "/auth/mfa/verificar",
            {"token_mfa": r["token_mfa"], "codigo": totp.codigo_para(adm["secreto"], time.time())},
        )

    async def acciones(self, accion: str) -> int:
        return (await self.sql("SELECT count(*) AS n FROM auditoria WHERE accion = $1", accion))[0]["n"]

    async def empresa(self, razon_social: str = "Empresa Demo SAC") -> uuid.UUID:
        """Crea un cliente (empresa) directamente en la BD con un RUC sintetico valido y unico."""
        n = (await self.sql("SELECT count(*) AS n FROM cliente"))[0]["n"]
        base = f"2011{n:06d}"
        r = await self.sql(
            "INSERT INTO cliente (razon_social, ruc) VALUES ($1,$2) RETURNING id_cliente",
            razon_social,
            base + digito_verificador_ruc(base),
        )
        return r[0]["id_cliente"]

    async def reclutador(self, correo: str, nombres: str = "Rec Ejemplo") -> tuple[uuid.UUID, uuid.UUID]:
        """Crea usuario reclutador + perfil. Devuelve (id_usuario, id_reclutador)."""
        uid = await self.crear(correo, "reclutador")
        r = await self.sql(
            "INSERT INTO reclutador (id_usuario, nombres) VALUES ($1,$2) RETURNING id_reclutador", uid, nombres
        )
        return uid, r[0]["id_reclutador"]

    @staticmethod
    def jwt(uid: uuid.UUID, rol: str) -> str:
        """Token de acceso valido emitido directamente (el login/MFA ya se prueba en test_sv07)."""
        return seguridad.crear_jwt(uid, rol, seguridad.TIPO_ACCESO, 15)

    async def admin(self, correo: str = "admin@tawa.pe") -> tuple[uuid.UUID, str]:
        uid = await self.crear(correo, "admin")
        return uid, self.jwt(uid, "admin")

    async def rec(self, correo: str, nombres: str = "Rec Ejemplo") -> tuple[uuid.UUID, str, str]:
        """(id_reclutador, token, correo) de un reclutador nuevo."""
        uid, idr = await self.reclutador(correo, nombres)
        return idr, self.jwt(uid, "reclutador"), correo

    async def usuario_cliente(self, correo: str, id_cliente: uuid.UUID) -> str:
        """Usuario con rol cliente ligado a una empresa existente. Devuelve su token."""
        r = await self.sql(
            "INSERT INTO usuario (correo, hash_clave, rol, id_cliente) "
            "VALUES ($1,$2,'cliente',$3) RETURNING id_usuario",
            correo,
            seguridad.hashear_clave(CLAVE),
            id_cliente,
        )
        return self.jwt(r[0]["id_usuario"], "cliente")

    async def vacante(self, token: str, id_cliente: uuid.UUID, **kw: Any) -> dict[str, Any]:
        cuerpo = {"id_cliente": str(id_cliente), "cargo": "Analista de Datos", **kw}
        r = await self.req("POST", "/vacantes", token, json=cuerpo)
        assert r.status_code == 201, r.text
        return r.json()

    async def vacante_publicada(self, token: str, id_cliente: uuid.UUID, **kw: Any) -> dict[str, Any]:
        v = await self.vacante(
            token, id_cliente, descripcion="Descripcion suficientemente larga para publicar.", ubicacion="Lima", **kw
        )
        r = await self.req("POST", f"/vacantes/{v['id_vacante']}/publicar", token)
        assert r.status_code == 200, r.text
        return r.json()

    async def sembrar_postulacion(self, id_vacante: str, dni: str = "12345678", nombre: str = "Ana Test") -> uuid.UUID:
        """Inserta candidato (cifrado de verdad) + postulacion directamente en la BD. Devuelve id_candidato."""
        from api_core.core import cifrado
        from api_core.core.indice_ciego import indice
        from api_core.postulaciones.servicio import aad_dni

        idc = uuid.uuid4()
        await self.sql(
            "INSERT INTO candidato (id_candidato, nombre_completo, dni_cifrado, dni_indice) VALUES ($1,$2,$3,$4)",
            idc,
            nombre,
            cifrado.cifrar(dni.encode(), aad_dni(idc)),
            indice("dni", dni),
        )
        await self.sql(
            "INSERT INTO postulacion (id_vacante, id_candidato, id_portal) VALUES ($1,$2,1)", uuid.UUID(id_vacante), idc
        )
        return idc

    async def token(self, correo: str, clave: str = CLAVE) -> str:
        return (await self.sesion(correo, clave))["acceso"]

    async def req(self, metodo: str, ruta: str, token: str | None = None, **kw: Any) -> Response:
        cab = {"Authorization": f"Bearer {token}"} if token else {}
        return await self.c.request(metodo, f"/api/v1{ruta}", headers=cab, **kw)


@pytest.fixture
async def api(bd, monkeypatch):
    url, nombre = bd
    monkeypatch.setenv(
        "TAWA_BASE_DATOS_URL",
        con_bd(URL_ADMIN, nombre, ROL_APP, "app_pw").replace("postgresql://", "postgresql+asyncpg://"),
    )
    obtener_configuracion.cache_clear()
    await cerrar_motor()
    monkeypatch.setattr(seguridad, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))  # velocidad
    monkeypatch.setattr(seguridad, "_hash_ficticio", None)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://prueba") as c:
        yield Api(c, url)
    await cerrar_motor()
    obtener_configuracion.cache_clear()
