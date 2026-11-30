"""Reglas, auditoría y acceso a las etapas de la postulación."""

import pytest

from api_core.core.config import obtener_configuracion
from api_core.sembrar_demo import id_demo, sembrar
from tests.pg_util import URL_ADMIN

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]


async def test_avanzar_postulacion_valida_rol_etapa_y_estado_de_vacante(api, monkeypatch):
    monkeypatch.setattr(obtener_configuracion(), "entorno", "desarrollo")
    await sembrar()
    vacante = id_demo("vacante", "en_proceso")
    candidaturas = await api.sql("SELECT id_postulacion FROM postulacion WHERE id_vacante = $1", vacante)
    id_postulacion = candidaturas[0]["id_postulacion"]
    ruta = f"/postulaciones/{vacante}/{id_postulacion}/estado"
    reclutador = api.jwt(id_demo("usuario", "RECLUTADOR_A"), "reclutador")
    ajeno = api.jwt(id_demo("usuario", "RECLUTADOR_B"), "reclutador")
    cliente = api.jwt(id_demo("usuario", "CLIENTE_A"), "cliente")
    admin = api.jwt(id_demo("usuario", "ADMIN"), "admin")
    datos = {"estado_actual": "recibida", "estado": "preseleccionada"}
    assert (await api.req("PATCH", ruta, cliente, json=datos)).status_code == 403
    assert (await api.req("PATCH", ruta, ajeno, json=datos)).status_code == 404
    invalido = await api.req("PATCH", ruta, reclutador, json={**datos, "estado": "entrevista"})
    assert invalido.json()["codigo"] == "TRANSICION_POSTULACION_INVALIDA"
    assert (await api.req("PATCH", ruta, reclutador, json=datos)).json() == {"estado": "preseleccionada"}
    repetido = await api.req("PATCH", ruta, admin, json=datos)
    assert repetido.json()["codigo"] == "POSTULACION_DESACTUALIZADA"
    assert await api.acciones("postulacion_estado_cambiado") == 1
    cierre = await api.req("POST", f"/vacantes/{vacante}/cerrar", admin, json={"motivo": "Cierre de la prueba"})
    assert cierre.status_code == 200
    fuera = await api.req("PATCH", ruta, reclutador, json={"estado_actual": "preseleccionada", "estado": "entrevista"})
    assert fuera.json()["codigo"] == "VACANTE_FUERA_DE_PROCESO"
