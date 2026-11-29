"""Integracion con PostgreSQL real. Define TAWA_TEST_PG_URL (superusuario), p. ej.
postgresql://postgres@127.0.0.1:5432/postgres
Verifica: migracion limpia, ausencia de deriva modelo/BD, inmutabilidad de auditoria y privilegios minimos.
"""

import os
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest

URL_ADMIN = os.environ.get("TAWA_TEST_PG_URL")
pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]
RAIZ = Path(__file__).resolve().parents[1]
ROL_APP = "tawa_app_test"


def _con_bd(url: str, bd: str, usuario: str | None = None, clave: str | None = None) -> str:
    p = urlsplit(url)
    host = p.hostname or "127.0.0.1"
    cred = ""
    if usuario:
        cred = f"{usuario}:{clave}@" if clave else f"{usuario}@"
    elif p.username:
        cred = f"{p.username}:{p.password}@" if p.password else f"{p.username}@"
    netloc = f"{cred}{host}" + (f":{p.port}" if p.port else "")
    return urlunsplit((p.scheme, netloc, f"/{bd}", "", ""))


def _alembic(bd_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    entorno = {
        **os.environ,
        "TAWA_BD_MIGRACION_URL": bd_url.replace("postgresql://", "postgresql+asyncpg://"),
        "TAWA_BD_ROL_APP": ROL_APP,
    }
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.fixture
async def bd():
    nombre = f"tawa_t_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(URL_ADMIN)
    await admin.execute(f"DROP ROLE IF EXISTS {ROL_APP}")
    await admin.execute(f"CREATE ROLE {ROL_APP} LOGIN PASSWORD 'app_pw'")
    await admin.execute(f"CREATE DATABASE {nombre}")
    url = _con_bd(URL_ADMIN, nombre)
    r = _alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    yield url, nombre
    await admin.execute(f"DROP DATABASE {nombre} WITH (FORCE)")
    await admin.execute(f"DROP ROLE IF EXISTS {ROL_APP}")
    await admin.close()


async def _sembrar(conn) -> tuple[object, int]:
    uid = await conn.fetchval(
        "INSERT INTO usuario (correo, hash_clave, rol) VALUES ('a@tawa.pe','x','admin') RETURNING id_usuario"
    )
    ev = await conn.fetchval(
        "INSERT INTO auditoria (id_usuario, accion, entidad) VALUES ($1,'login','usuario') RETURNING id_evento", uid
    )
    return uid, ev


async def test_sin_deriva_entre_modelo_y_migraciones(bd):
    url, _ = bd
    r = _alembic(url, "check")
    assert r.returncode == 0, r.stdout + r.stderr


async def test_auditoria_rechaza_update_delete_truncate_incluso_al_propietario(bd):
    url, _ = bd
    c = await asyncpg.connect(url)
    _, ev = await _sembrar(c)
    for sql in ("UPDATE auditoria SET accion='x'", "DELETE FROM auditoria", "TRUNCATE auditoria"):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await c.execute(sql)
    assert await c.fetchval("SELECT count(*) FROM auditoria WHERE id_evento=$1", ev) == 1
    await c.close()


async def test_rol_app_solo_inserta_y_lee_auditoria(bd):
    url, nombre = bd
    admin = await asyncpg.connect(url)
    uid, _ = await _sembrar(admin)
    await admin.close()
    app = await asyncpg.connect(_con_bd(URL_ADMIN, nombre, ROL_APP, "app_pw"))
    await app.execute("INSERT INTO auditoria (id_usuario, accion, entidad) VALUES ($1,'x','y')", uid)
    assert await app.fetchval("SELECT count(*) FROM auditoria") == 2
    for sql in ("UPDATE auditoria SET accion='z'", "DELETE FROM auditoria", "TRUNCATE auditoria"):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app.execute(sql)
    # puede operar sobre usuario
    await app.execute("UPDATE usuario SET intentos_fallidos = 1")
    await app.close()


async def test_restricciones_de_usuario(bd):
    url, _ = bd
    c = await asyncpg.connect(url)
    with pytest.raises(asyncpg.CheckViolationError):
        await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('a@b.pe','x','superuser')")
    with pytest.raises(asyncpg.CheckViolationError):
        await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('MAY@b.pe','x','admin')")
    await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('ok@b.pe','x','cliente')")
    with pytest.raises(asyncpg.UniqueViolationError):
        await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('ok@b.pe','x','cliente')")
    await c.close()


async def test_downgrade_y_upgrade_reversible(bd):
    url, _ = bd
    assert _alembic(url, "downgrade", "base").returncode == 0
    r = _alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr


async def test_sesion_asincrona_de_la_aplicacion(bd, monkeypatch):
    from sqlalchemy import text

    from api_core.core import config, db

    _, nombre = bd
    monkeypatch.setenv(
        "TAWA_BASE_DATOS_URL",
        _con_bd(URL_ADMIN, nombre, ROL_APP, "app_pw").replace("postgresql://", "postgresql+asyncpg://"),
    )
    config.obtener_configuracion.cache_clear()
    try:
        gen = db.obtener_sesion()
        sesion = await anext(gen)
        assert (await sesion.execute(text("SELECT 1"))).scalar() == 1
        await gen.aclose()
    finally:
        await db.cerrar_motor()
        config.obtener_configuracion.cache_clear()
