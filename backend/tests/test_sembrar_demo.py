"""Ejecuta el sembrado con el rol de aplicación y PostgreSQL real."""

import pytest

from api_core.core.config import obtener_configuracion
from api_core.sembrar_demo import CUENTAS, id_demo, sembrar
from tests.pg_util import URL_ADMIN

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]


async def test_semilla_cuentas_accesibles_datos_aislados_y_repeticion_segura(api, monkeypatch):
    monkeypatch.setattr(obtener_configuracion(), "entorno", "desarrollo")
    clave = "Una frase personal de prueba #839"
    monkeypatch.setenv("TAWA_DEMO_RECLUTADOR_A_CLAVE", clave)
    creadas = dict(await sembrar())
    assert len(creadas) == 5
    assert creadas[CUENTAS[1]] == clave
    admin = await api.login(CUENTAS[0].correo, creadas[CUENTAS[0]])
    assert admin.json()["estado"] == "mfa_enrolamiento_requerido"
    cliente = await api.sesion(CUENTAS[3].correo, creadas[CUENTAS[3]])
    lista = await api.req("GET", "/vacantes", cliente["acceso"])
    assert [v["id_vacante"] for v in lista.json()["items"]] == [str(id_demo("vacante", "en_proceso"))]
    assert await api.acciones("escenario_demo_sembrado") == 1

    await api.sql(
        "UPDATE vacante SET cargo = 'Cambios de prueba' WHERE id_vacante = $1", id_demo("vacante", "borrador")
    )
    monkeypatch.setenv("TAWA_DEMO_RECLUTADOR_A_CLAVE", "Otra contraseña de prueba #401")
    assert all(acceso is None for _, acceso in await sembrar())
    assert (await api.login(CUENTAS[1].correo, clave)).status_code == 200
    assert await api.acciones("escenario_demo_sembrado") == 1
    assert len(await api.sql("SELECT 1 FROM postulacion")) == 3
    assert len(await api.sql("SELECT 1 FROM vacante WHERE cargo = 'Cambios de prueba'")) == 1


async def test_semilla_protegida_y_atomica(api, monkeypatch):
    config = obtener_configuracion()
    monkeypatch.setattr(config, "entorno", "produccion")
    with pytest.raises(ValueError, match="solo está habilitada"):
        await sembrar()
    monkeypatch.setattr(config, "entorno", "desarrollo")
    await api.sql("UPDATE portal_origen SET activo = false WHERE nombre = 'Carga manual'")
    with pytest.raises(ValueError, match="Carga manual"):
        await sembrar()
    for tabla in ("usuario", "auditoria", "cliente", "vacante", "postulacion"):
        assert not await api.sql(f"SELECT 1 FROM {tabla}")
