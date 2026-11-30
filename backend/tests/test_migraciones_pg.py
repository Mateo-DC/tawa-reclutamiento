"""Integracion con PostgreSQL real. Define TAWA_TEST_PG_URL (superusuario), p. ej.
postgresql://postgres@127.0.0.1:5432/postgres
Verifica: migracion limpia, ausencia de deriva modelo/BD, inmutabilidad de auditoria y privilegios minimos.
"""

import asyncpg
import pytest

from tests.pg_util import ROL_APP, URL_ADMIN
from tests.pg_util import alembic as _alembic
from tests.pg_util import con_bd as _con_bd

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]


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
    # Etapa 2: un usuario `cliente` DEBE pertenecer a una empresa, y solo ellos
    with pytest.raises(asyncpg.CheckViolationError):
        await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('ok@b.pe','x','cliente')")
    idc = await c.fetchval(
        "INSERT INTO cliente (razon_social, ruc) VALUES ('Empresa SA','20100070970') RETURNING id_cliente"
    )
    with pytest.raises(asyncpg.CheckViolationError):
        await c.execute(
            "INSERT INTO usuario (correo, hash_clave, rol, id_cliente) VALUES ('adm@b.pe','x','admin',$1)", idc
        )
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await c.execute(
            "INSERT INTO usuario (correo, hash_clave, rol, id_cliente) "
            "VALUES ('f@b.pe','x','cliente',gen_random_uuid())"
        )
    await c.execute(
        "INSERT INTO usuario (correo, hash_clave, rol, id_cliente) VALUES ('ok@b.pe','x','cliente',$1)", idc
    )
    with pytest.raises(asyncpg.UniqueViolationError):
        await c.execute(
            "INSERT INTO usuario (correo, hash_clave, rol, id_cliente) VALUES ('ok@b.pe','x','cliente',$1)", idc
        )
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


async def test_migracion_0003_sobre_una_bd_con_datos_de_la_etapa_1():
    """Despliegue real: ya hay usuarios (incluidos `cliente` sin empresa, posible en la Etapa 1) al migrar a 0003."""
    import secrets

    nombre = f"tawa_m_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(URL_ADMIN)
    await admin.execute(f"DROP ROLE IF EXISTS {ROL_APP}")
    await admin.execute(f"CREATE ROLE {ROL_APP} LOGIN PASSWORD 'app_pw'")
    await admin.execute(f"CREATE DATABASE {nombre}")
    url = _con_bd(URL_ADMIN, nombre)
    try:
        assert _alembic(url, "upgrade", "0002").returncode == 0
        c = await asyncpg.connect(url)
        await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('adm@t.pe','x','admin')")
        await c.execute(
            "INSERT INTO usuario (correo, hash_clave, rol, id_cliente) "
            "VALUES ('cli@t.pe','x','cliente',gen_random_uuid())"
        )
        await c.close()
        r = _alembic(url, "upgrade", "head")
        assert r.returncode == 0, r.stderr
        c = await asyncpg.connect(url)
        filas = {f["correo"]: f for f in await c.fetch("SELECT correo, activo, id_cliente FROM usuario")}
        assert filas["adm@t.pe"]["activo"] is True
        sin_empresa = filas["cli@t.pe"]
        assert sin_empresa["activo"] is False and sin_empresa["id_cliente"] is None  # sin empresa: no opera
        assert await c.fetchval("SELECT count(*) FROM portal_origen") == 3
        # la regla rige hacia adelante aunque haya filas previas que no la cumplen
        with pytest.raises(asyncpg.CheckViolationError):
            await c.execute("INSERT INTO usuario (correo, hash_clave, rol) VALUES ('nuevo@t.pe','x','cliente')")
        await c.close()
        assert _alembic(url, "downgrade", "0002").returncode == 0
        assert _alembic(url, "upgrade", "head").returncode == 0
    finally:
        await admin.execute(f"DROP DATABASE {nombre} WITH (FORCE)")
        await admin.execute(f"DROP ROLE IF EXISTS {ROL_APP}")
        await admin.close()


async def test_indice_trigram_y_privilegios_de_la_app_en_la_etapa_2(bd):
    url, nombre = bd
    c = await asyncpg.connect(url)
    idx = await c.fetchval("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_candidato_nombre_trgm'")
    assert idx and "gin" in idx and "gin_trgm_ops" in idx  # lo usara la deduplicacion difusa (Etapa 3)
    await c.close()
    app = await asyncpg.connect(_con_bd(URL_ADMIN, nombre, ROL_APP, "app_pw"))
    for tabla in ("cliente", "vacante", "portal_origen", "candidato", "postulacion"):
        assert await app.fetchval(f"SELECT count(*) FROM {tabla}") >= 0
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app.execute("DROP TABLE vacante")  # la app no tiene DDL
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app.execute("UPDATE auditoria SET accion = 'x'")  # y la auditoria sigue siendo de solo insercion
    await app.close()
