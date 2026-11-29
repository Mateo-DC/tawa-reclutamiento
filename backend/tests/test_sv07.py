"""SV-07 de extremo a extremo contra PostgreSQL real: login, MFA, bloqueo, refresco, RBAC, auditoria."""

import asyncio
import json
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import pytest
from argon2 import PasswordHasher
from httpx import ASGITransport, AsyncClient, Response

from api_core.core import seguridad
from api_core.core.config import obtener_configuracion
from api_core.core.db import cerrar_motor
from api_core.identidad import cli, totp
from api_core.main import app
from tests.pg_util import ROL_APP, URL_ADMIN, con_bd

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]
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
        r = await self.sql(
            "INSERT INTO usuario (correo, hash_clave, rol, activo) VALUES ($1,$2,$3,$4) RETURNING id_usuario",
            correo,
            seguridad.hashear_clave(clave),
            rol,
            activo,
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


# ------------------------------------------------------------------ login y MFA


async def test_primer_login_admin_exige_enrolamiento_y_no_emite_tokens_de_acceso(api):
    await api.crear("admin@tawa.pe", "admin", CLAVE_ADMIN)
    r = await api.login("admin@tawa.pe", CLAVE_ADMIN)
    assert r.status_code == 200
    d = r.json()
    assert d["estado"] == "mfa_enrolamiento_requerido" and d["tokens"] is None
    # el token temporal NO sirve como token de acceso
    assert (
        await api.c.get("/api/v1/auth/yo", headers={"Authorization": f"Bearer {d['token_mfa']}"})
    ).status_code == 401


async def test_enrolamiento_activacion_secreto_cifrado_y_codigos(api):
    adm = await api.admin_con_mfa()
    assert len(adm["codigos"]) == 10 and len(set(adm["codigos"])) == 10
    fila = (await api.sql("SELECT secreto_mfa, mfa_activo, hash_clave FROM usuario WHERE correo='admin@tawa.pe'"))[0]
    assert (
        fila["mfa_activo"] and bytes(fila["secreto_mfa"]) and adm["secreto"].encode() not in bytes(fila["secreto_mfa"])
    )
    assert fila["hash_clave"].startswith("$argon2id$")
    n = (await api.sql("SELECT count(*) AS n FROM codigo_recuperacion_mfa"))[0]["n"]
    assert n == 10
    textos = " ".join(r["hash_codigo"] for r in await api.sql("SELECT hash_codigo FROM codigo_recuperacion_mfa"))
    assert not any(c.replace("-", "") in textos for c in adm["codigos"])  # solo hashes
    yo = await api.c.get("/api/v1/auth/yo", headers={"Authorization": f"Bearer {adm['tokens']['acceso']}"})
    assert yo.status_code == 200 and yo.json()["rol"] == "admin" and "hash_clave" not in yo.text


async def test_activar_con_codigo_incorrecto_falla(api):
    await api.crear("admin@tawa.pe", "admin", CLAVE_ADMIN)
    tok = (await api.login("admin@tawa.pe", CLAVE_ADMIN)).json()["token_mfa"]
    assert (
        await api.post("/auth/mfa/activar", {"token_mfa": tok, "codigo": "123456"})
    ).status_code == 409  # sin enrolar
    await api.post("/auth/mfa/enrolar", {"token_mfa": tok})
    r = await api.post("/auth/mfa/activar", {"token_mfa": tok, "codigo": "000000"})
    assert r.status_code == 401 and r.json()["codigo"] == "CODIGO_MFA_INVALIDO"


async def test_enrolar_exige_token_de_enrolamiento_y_rechaza_si_ya_activo(api):
    adm = await api.admin_con_mfa()
    assert (await api.post("/auth/mfa/enrolar", {"token_mfa": adm["tokens"]["acceso"]})).status_code == 401
    uid = (await api.sql("SELECT id_usuario FROM usuario WHERE correo='admin@tawa.pe'"))[0]["id_usuario"]
    tok = seguridad.crear_jwt(uid, "admin", seguridad.TIPO_PREAUTH_ENROLAR, 5)
    r = await api.post("/auth/mfa/enrolar", {"token_mfa": tok})
    assert r.status_code == 409 and r.json()["codigo"] == "MFA_YA_ACTIVO"


async def test_login_con_mfa_y_anti_repeticion(api):
    adm = await api.admin_con_mfa()
    await api.sql("UPDATE usuario SET mfa_ultimo_paso = 0")
    tok = (await api.login(adm["correo"], CLAVE_ADMIN)).json()
    assert tok["estado"] == "mfa_requerido"
    codigo = totp.codigo_para(adm["secreto"], time.time())
    ok = await api.post("/auth/mfa/verificar", {"token_mfa": tok["token_mfa"], "codigo": codigo})
    assert ok.status_code == 200 and ok.json()["tipo_token"] == "Bearer" and ok.json()["expira_en"] == 900
    tok2 = (await api.login(adm["correo"], CLAVE_ADMIN)).json()
    rep = await api.post("/auth/mfa/verificar", {"token_mfa": tok2["token_mfa"], "codigo": codigo})  # mismo codigo
    assert rep.status_code == 401 and rep.json()["codigo"] == "CODIGO_MFA_INVALIDO"


async def test_codigo_de_recuperacion_funciona_una_sola_vez(api):
    adm = await api.admin_con_mfa()
    cod = adm["codigos"][0]
    for esperado in (200, 401):
        tok = (await api.login(adm["correo"], CLAVE_ADMIN)).json()["token_mfa"]
        r = await api.post("/auth/mfa/verificar", {"token_mfa": tok, "codigo": cod.lower()})
        assert r.status_code == esperado
    assert await api.acciones("mfa_recuperacion_usada") == 1


async def test_mfa_incorrecto_cuenta_para_el_bloqueo(api):
    adm = await api.admin_con_mfa()
    tok = (await api.login(adm["correo"], CLAVE_ADMIN)).json()["token_mfa"]
    for _ in range(5):
        assert (await api.post("/auth/mfa/verificar", {"token_mfa": tok, "codigo": "000000"})).status_code == 401
    r = await api.post(
        "/auth/mfa/verificar", {"token_mfa": tok, "codigo": totp.codigo_para(adm["secreto"], time.time())}
    )
    assert r.status_code == 423 and r.json()["codigo"] == "CUENTA_BLOQUEADA"


async def test_token_mfa_no_sirve_para_otro_paso(api):
    adm = await api.admin_con_mfa()
    tok = (await api.login(adm["correo"], CLAVE_ADMIN)).json()["token_mfa"]
    r = await api.post(
        "/auth/mfa/activar", {"token_mfa": tok, "codigo": "123456"}
    )  # token de verificacion != enrolamiento
    assert r.status_code == 401


# ------------------------------------------------------------------ credenciales y bloqueo


async def test_bloqueo_a_los_5_intentos_y_desbloqueo_manual_por_admin(api):
    adm = await api.admin_con_mfa()
    uid = await api.crear("rec@tawa.pe")
    for _ in range(5):
        r = await api.login("rec@tawa.pe", "clave-equivocada-123")
        assert r.status_code == 401 and r.json()["codigo"] == "CREDENCIALES_INVALIDAS"
    r = await api.login("rec@tawa.pe", CLAVE)  # clave correcta pero bloqueada
    assert r.status_code == 423 and 0 < r.json()["detalle"]["reintentar_en_segundos"] <= 900
    assert (await api.acciones("login_fallido"), await api.acciones("bloqueo_cuenta")) == (5, 1)

    d = await api.post(f"/usuarios/{uid}/desbloquear", token=adm["tokens"]["acceso"])
    assert d.status_code == 200 and d.json()["bloqueado_hasta"] is None
    assert (await api.login("rec@tawa.pe", CLAVE)).json()["estado"] == "autenticado"
    assert await api.acciones("usuario_desbloqueado") == 1


async def test_bloqueo_expira_solo_y_el_exito_reinicia_el_contador(api):
    await api.crear("rec@tawa.pe")
    for _ in range(5):
        await api.login("rec@tawa.pe", "clave-equivocada-123")
    assert (await api.login("rec@tawa.pe", CLAVE)).status_code == 423
    await api.sql("UPDATE usuario SET bloqueado_hasta = now() - interval '1 second'")
    assert (await api.login("rec@tawa.pe", CLAVE)).status_code == 200
    fila = (await api.sql("SELECT intentos_fallidos, bloqueado_hasta FROM usuario"))[0]
    assert fila["intentos_fallidos"] == 0 and fila["bloqueado_hasta"] is None


async def test_intentos_fallidos_se_reinician_tras_exito(api):
    await api.crear("rec@tawa.pe")
    for _ in range(4):
        await api.login("rec@tawa.pe", "clave-equivocada-123")
    assert (await api.login("rec@tawa.pe", CLAVE)).status_code == 200
    for _ in range(4):  # otros 4: no deben bloquear
        await api.login("rec@tawa.pe", "clave-equivocada-123")
    assert (await api.login("rec@tawa.pe", CLAVE)).status_code == 200


async def test_usuario_inexistente_e_inactivo_no_se_distinguen_de_clave_incorrecta(api):
    await api.crear("rec@tawa.pe")
    await api.crear("baja@tawa.pe", activo=False)
    cuerpos = []
    for correo, clave in (("rec@tawa.pe", "mala-clave-larga-1"), ("nadie@tawa.pe", CLAVE), ("baja@tawa.pe", CLAVE)):
        r = await api.login(correo, clave)
        assert r.status_code == 401
        cuerpos.append(r.json())
    assert cuerpos[0] == cuerpos[1] == cuerpos[2]
    assert (await api.sql("SELECT count(*) AS n FROM auditoria WHERE id_usuario IS NULL AND accion='login_fallido'"))[
        0
    ]["n"] == 1


async def test_correo_en_mayusculas_se_normaliza(api):
    await api.crear("rec@tawa.pe")
    assert (await api.login("REC@Tawa.PE")).status_code == 200


async def test_validacion_no_devuelve_los_valores_enviados(api):
    r = await api.post("/auth/login", {"correo": "no-es-correo", "clave": "SECRETO-X"})
    assert r.status_code == 422 and "SECRETO-X" not in r.text and "no-es-correo" not in r.text
    r = await api.post("/auth/login", {"correo": "a@tawa.pe", "clave": "x", "extra": 1})
    assert r.status_code == 422


# ------------------------------------------------------------------ RBAC


ADMIN_ONLY = [
    ("POST", "/usuarios"),
    ("GET", "/usuarios"),
    ("PATCH", f"/usuarios/{uuid.uuid4()}"),
    ("POST", f"/usuarios/{uuid.uuid4()}/desbloquear"),
    ("POST", f"/usuarios/{uuid.uuid4()}/mfa/reiniciar"),
]
CUERPO = {"POST /usuarios": {"correo": "n@tawa.pe", "clave": "x", "rol": "cliente"}}


@pytest.mark.parametrize("rol", ["reclutador", "cliente"])
async def test_cero_accesos_fuera_de_rol(api, rol):
    await api.crear("u@tawa.pe", rol)
    tok = (await api.sesion("u@tawa.pe"))["acceso"]
    antes = await api.acciones("acceso_denegado")
    for metodo, ruta in ADMIN_ONLY:
        r = await api.c.request(
            metodo,
            f"/api/v1{ruta}",
            json=CUERPO.get(f"{metodo} {ruta}", {"activo": True}),
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r.status_code == 403, (metodo, ruta, r.text)
        assert r.json()["codigo"] == "ACCESO_DENEGADO"
    assert await api.acciones("acceso_denegado") - antes == len(ADMIN_ONLY)  # todo intento queda auditado
    assert (await api.sql("SELECT count(*) AS n FROM usuario"))[0]["n"] == 1  # y no se creo nada


async def test_sin_token_o_token_invalido_es_401(api):
    for metodo, ruta in ADMIN_ONLY + [("GET", "/auth/yo")]:
        assert (await api.c.request(metodo, f"/api/v1{ruta}", json={})).status_code == 401
        r = await api.c.request(metodo, f"/api/v1{ruta}", json={}, headers={"Authorization": "Bearer basura"})
        assert r.status_code == 401 and r.json()["codigo"] == "TOKEN_INVALIDO"


async def test_token_de_acceso_expirado(api):
    uid = await api.crear("rec@tawa.pe")
    vencido = seguridad.crear_jwt(uid, "reclutador", seguridad.TIPO_ACCESO, -1)
    r = await api.c.get("/api/v1/auth/yo", headers={"Authorization": f"Bearer {vencido}"})
    assert r.status_code == 401 and r.json()["codigo"] == "TOKEN_EXPIRADO"


async def test_el_rol_vigente_es_el_de_la_bd_no_el_del_token(api):
    uid = await api.crear("rec@tawa.pe", "reclutador")
    falso = seguridad.crear_jwt(uid, "admin", seguridad.TIPO_ACCESO, 15)  # token que afirma ser admin
    r = await api.c.get("/api/v1/usuarios", headers={"Authorization": f"Bearer {falso}"})
    assert r.status_code == 403


# ------------------------------------------------------------------ refresco y sesion


async def test_refresco_rota_y_la_reutilizacion_revoca_la_cadena(api):
    await api.crear("rec@tawa.pe")
    t1 = await api.sesion("rec@tawa.pe")
    r2 = await api.post("/auth/refresh", {"refresco": t1["refresco"]})
    assert r2.status_code == 200
    t2 = r2.json()
    assert t2["refresco"] != t1["refresco"]
    ro = await api.post("/auth/refresh", {"refresco": t1["refresco"]})  # reutilizacion del anterior
    assert ro.status_code == 401 and ro.json()["codigo"] == "TOKEN_REUTILIZADO"
    assert (await api.post("/auth/refresh", {"refresco": t2["refresco"]})).status_code == 401  # cadena revocada
    assert await api.acciones("reuso_token_refresco") == 1


async def test_refresco_concurrente_solo_gana_uno_y_la_cadena_queda_revocada(api):
    await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    rs = await asyncio.gather(*[api.post("/auth/refresh", {"refresco": t["refresco"]}) for _ in range(2)])
    assert sorted(r.status_code for r in rs) == [200, 401]
    ganador = next(r for r in rs if r.status_code == 200).json()
    assert (await api.post("/auth/refresh", {"refresco": ganador["refresco"]})).status_code == 401


async def test_refresco_se_serializa_por_cadena_con_bloqueo_consultivo(api):
    """Determinista: si otra transaccion retiene el bloqueo de la cadena, el refresco debe esperar."""
    await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    familia = (await api.sql("SELECT familia FROM token_refresco"))[0]["familia"]
    con = await asyncpg.connect(api.url)
    try:
        tx = con.transaction()
        await tx.start()
        await con.execute("SELECT pg_advisory_xact_lock(hashtextextended($1::text, 0))", str(familia))
        tarea = asyncio.create_task(api.post("/auth/refresh", {"refresco": t["refresco"]}))
        await asyncio.sleep(1.0)
        assert not tarea.done(), "el refresco no espero al bloqueo de la cadena"
        await tx.commit()
        assert (await asyncio.wait_for(tarea, 10)).status_code == 200
    finally:
        await con.close()


async def test_refresco_guarda_solo_hash(api):
    await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    assert t["refresco"] not in json.dumps(
        [dict(r) for r in await api.sql("SELECT * FROM token_refresco")], default=str
    )


async def test_logout_revoca_y_es_idempotente(api):
    await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    assert (await api.post("/auth/logout", {"refresco": t["refresco"]})).status_code == 204
    assert (await api.post("/auth/logout", {"refresco": t["refresco"]})).status_code == 204
    assert (await api.post("/auth/logout", {"refresco": "x" * 43})).status_code == 204
    assert (await api.post("/auth/refresh", {"refresco": t["refresco"]})).status_code == 401


async def test_refresco_expirado(api):
    await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    await api.sql("UPDATE token_refresco SET expira_en = now() - interval '1 minute'")
    r = await api.post("/auth/refresh", {"refresco": t["refresco"]})
    assert r.status_code == 401 and r.json()["codigo"] == "TOKEN_EXPIRADO"


async def test_refresco_dura_7_dias(api):
    await api.crear("rec@tawa.pe")
    await api.sesion("rec@tawa.pe")
    exp = (await api.sql("SELECT expira_en FROM token_refresco"))[0]["expira_en"]
    assert timedelta(days=6, hours=23) < exp - datetime.now(UTC) <= timedelta(days=7)


async def test_desactivar_usuario_invalida_acceso_y_refresco_de_inmediato(api):
    adm = await api.admin_con_mfa()
    uid = await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    hdr = adm["tokens"]["acceso"]
    r = await api.c.patch(f"/api/v1/usuarios/{uid}", json={"activo": False}, headers={"Authorization": f"Bearer {hdr}"})
    assert r.status_code == 200 and r.json()["activo"] is False
    assert (await api.c.get("/api/v1/auth/yo", headers={"Authorization": f"Bearer {t['acceso']}"})).status_code == 401
    assert (await api.post("/auth/refresh", {"refresco": t["refresco"]})).status_code == 401
    assert (await api.login("rec@tawa.pe")).status_code == 401
    await api.c.patch(f"/api/v1/usuarios/{uid}", json={"activo": True}, headers={"Authorization": f"Bearer {hdr}"})
    assert (await api.login("rec@tawa.pe")).status_code == 200


async def test_admin_no_puede_desactivarse_a_si_mismo(api):
    adm = await api.admin_con_mfa()
    uid = (await api.sql("SELECT id_usuario FROM usuario"))[0]["id_usuario"]
    r = await api.c.patch(
        f"/api/v1/usuarios/{uid}",
        json={"activo": False},
        headers={"Authorization": f"Bearer {adm['tokens']['acceso']}"},
    )
    assert r.status_code == 409 and r.json()["codigo"] == "AUTODESACTIVACION"


async def test_cambiar_clave(api):
    await api.crear("rec@tawa.pe")
    t = await api.sesion("rec@tawa.pe")
    h = t["acceso"]
    assert (
        await api.post(
            "/auth/cambiar-clave", {"clave_actual": "mala-mala-mala-1", "clave_nueva": "Nueva clave muy larga 55"}, h
        )
    ).status_code == 401
    d = await api.post("/auth/cambiar-clave", {"clave_actual": CLAVE, "clave_nueva": "corta"}, h)
    assert d.status_code == 422 and d.json()["codigo"] == "CLAVE_NO_PERMITIDA"
    assert (
        await api.post("/auth/cambiar-clave", {"clave_actual": CLAVE, "clave_nueva": "Nueva clave muy larga 55"}, h)
    ).status_code == 204
    assert (await api.post("/auth/refresh", {"refresco": t["refresco"]})).status_code == 401  # sesiones cerradas
    assert (await api.login("rec@tawa.pe", CLAVE)).status_code == 401
    assert (await api.login("rec@tawa.pe", "Nueva clave muy larga 55")).status_code == 200


# ------------------------------------------------------------------ administracion de usuarios


async def test_crear_usuario(api):
    adm = await api.admin_con_mfa()
    h = adm["tokens"]["acceso"]
    base = {"correo": "Nueva.Rec@Tawa.pe", "clave": "clave larga de la reclutadora 3", "rol": "reclutador"}
    assert (await api.post("/usuarios", base, h)).status_code == 422  # reclutador sin nombres
    r = await api.post("/usuarios", {**base, "nombres": "Ana Torres", "cargo": "Senior"}, h)
    assert r.status_code == 201 and r.json()["correo"] == "nueva.rec@tawa.pe" and "hash_clave" not in r.text
    assert (await api.sql("SELECT nombres FROM reclutador"))[0]["nombres"] == "Ana Torres"
    dup = await api.post("/usuarios", {**base, "nombres": "Ana Torres"}, h)
    assert dup.status_code == 409 and dup.json()["codigo"] == "CORREO_EXISTENTE"
    debil = await api.post("/usuarios", {"correo": "x@tawa.pe", "clave": "password1234", "rol": "cliente"}, h)
    assert debil.status_code == 422 and debil.json()["codigo"] == "CLAVE_NO_PERMITIDA"
    cli_mal = await api.post(
        "/usuarios",
        {"correo": "y@tawa.pe", "clave": "clave larga distinta 8", "rol": "admin", "id_cliente": str(uuid.uuid4())},
        h,
    )
    assert cli_mal.status_code == 422
    assert (await api.login("nueva.rec@tawa.pe", "clave larga de la reclutadora 3")).status_code == 200
    ev = (await api.sql("SELECT detalle FROM auditoria WHERE accion='usuario_creado'"))[0]["detalle"]
    assert json.loads(ev) == {"rol": "reclutador"}


async def test_listado_paginado_por_cursor(api):
    adm = await api.admin_con_mfa()
    for i in range(5):
        await api.crear(f"u{i}@tawa.pe", "cliente")
    h = {"Authorization": f"Bearer {adm['tokens']['acceso']}"}
    vistos: list[str] = []
    cursor: str | None = None
    while True:
        r = await api.c.get(
            "/api/v1/usuarios", params={"limite": 2, **({"cursor": cursor} if cursor else {})}, headers=h
        )
        d = r.json()
        vistos += [i["id_usuario"] for i in d["items"]]
        cursor = d["siguiente_cursor"]
        if cursor is None:
            break
    assert len(vistos) == len(set(vistos)) == 6
    assert (await api.c.get("/api/v1/usuarios", params={"limite": 0}, headers=h)).status_code == 422


async def test_reiniciar_mfa_obliga_a_reenrolar(api):
    adm = await api.admin_con_mfa()
    otro = await api.admin_con_mfa("admin2@tawa.pe")
    uid = (await api.sql("SELECT id_usuario FROM usuario WHERE correo='admin2@tawa.pe'"))[0]["id_usuario"]
    r = await api.post(f"/usuarios/{uid}/mfa/reiniciar", token=adm["tokens"]["acceso"])
    assert r.status_code == 200 and r.json()["mfa_activo"] is False
    assert (await api.post("/auth/refresh", {"refresco": otro["tokens"]["refresco"]})).status_code == 401
    assert (await api.login("admin2@tawa.pe", CLAVE_ADMIN)).json()["estado"] == "mfa_enrolamiento_requerido"
    assert (await api.sql("SELECT count(*) AS n FROM codigo_recuperacion_mfa WHERE id_usuario=$1", uid))[0]["n"] == 0


# ------------------------------------------------------------------ auditoria y CLI


async def test_la_auditoria_no_contiene_datos_personales_ni_secretos(api):
    adm = await api.admin_con_mfa()
    await api.crear("rec@tawa.pe")
    await api.login("rec@tawa.pe", "clave-equivocada-123")
    await api.login("nadie@tawa.pe", "x")
    await api.post(
        "/auth/cambiar-clave",
        {"clave_actual": CLAVE, "clave_nueva": "Otra clave larga 2024"},
        (await api.sesion("rec@tawa.pe"))["acceso"],
    )
    filas = await api.sql("SELECT accion, entidad, id_entidad, detalle::text AS d FROM auditoria")
    volcado = json.dumps([dict(f) for f in filas])
    for prohibido in ("@", "tawa.pe", CLAVE, CLAVE_ADMIN, adm["secreto"], adm["tokens"]["refresco"]):
        assert prohibido not in volcado, prohibido
    acciones = {f["accion"] for f in filas}
    assert {"login_fallido", "mfa_activado", "login_ok", "clave_cambiada", "mfa_enrolamiento_iniciado"} <= acciones


async def test_eventos_de_auditoria_llevan_correlacion_e_ip(api):
    await api.crear("rec@tawa.pe")
    await api.c.post(
        "/api/v1/auth/login",
        json={"correo": "rec@tawa.pe", "clave": "mala-mala-mala-1"},
        headers={"X-Correlation-ID": "corr-abc-12345"},
    )
    f = (await api.sql("SELECT correlacion_id, host(ip_origen) AS ip FROM auditoria WHERE accion='login_fallido'"))[0]
    assert f["correlacion_id"] == "corr-abc-12345"
    assert f["ip"] is not None


async def test_cli_crear_admin_idempotente_y_con_politica(api, monkeypatch):
    assert await cli.crear_admin("Jefe@Tawa.pe", "una frase larga y nada obvia 12") == "creado"
    assert await cli.crear_admin("jefe@tawa.pe", "una frase larga y nada obvia 12") == "existente"
    with pytest.raises(SystemExit):
        await cli.crear_admin("otro@tawa.pe", "password1234")
    fila = (await api.sql("SELECT rol, correo, mfa_activo FROM usuario"))[0]
    assert (fila["rol"], fila["correo"], fila["mfa_activo"]) == ("admin", "jefe@tawa.pe", False)
    assert await api.acciones("admin_inicial_creado") == 1
    assert cli.main(["cli"]) == 2
    monkeypatch.delenv("TAWA_ADMIN_CORREO", raising=False)
    assert cli.main(["cli", "crear-admin"]) == 2


async def test_openapi_documenta_sv07(api):
    d = (await api.c.get("/api/v1/openapi.json")).json()
    for ruta in ("/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/mfa/verificar", "/api/v1/usuarios"):
        assert ruta in d["paths"]
    assert "HTTPBearer" in d["components"]["securitySchemes"]
    assert d["paths"]["/api/v1/auth/login"]["post"]["responses"].keys() >= {"200", "401", "423"}
