"""Contrato REST/SOAP y permisos del flujo de demostración."""

from pathlib import Path
from runpy import run_path
from threading import Thread

import pytest

from api_core.core.config import obtener_configuracion
from tests.pg_util import URL_ADMIN
from tests.test_vacantes import DESC, escenario

pytestmark = [pytest.mark.integracion, pytest.mark.skipif(not URL_ADMIN, reason="sin TAWA_TEST_PG_URL")]


@pytest.fixture
def soap_local(monkeypatch):
    script = Path(__file__).resolve().parents[2] / "infra/soap-workin/servidor.py"
    modulo = run_path(str(script))
    with modulo["ThreadingHTTPServer"](("127.0.0.1", 0), modulo["WorkinDemo"]) as servidor:
        hilo = Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        cfg = obtener_configuracion()
        monkeypatch.setattr(cfg, "entorno", "desarrollo")
        monkeypatch.setattr(cfg, "soap_demo_url", f"http://127.0.0.1:{servidor.server_port}/soap")
        try:
            yield cfg
        finally:
            servidor.shutdown()
            hilo.join()


async def test_difusion_demo_por_soap_idempotente_y_acotada(api, soap_local):
    e = await escenario(api)
    v = await api.vacante(e["ta"], e["x"], cargo="Analista <Demo> & QA", descripcion=DESC, ubicacion="Lima")
    ruta = f"/vacantes/{v['id_vacante']}"
    demo = ruta + "/difusion-demo"
    assert (await api.req("POST", demo, e["ta"])).status_code == 409
    assert (await api.req("POST", ruta + "/publicar", e["ta"])).status_code == 200
    assert (await api.req("POST", demo, e["cx"])).status_code == 403
    assert (await api.req("POST", demo, e["tb"])).status_code == 404
    r = await api.req("POST", demo, e["ta"])
    assert r.status_code == 200, r.text
    assert (await api.req("POST", demo, e["ta"])).json() == r.json()
    assert (await api.req("GET", ruta, e["ta"])).json()["estado"] == "publicada"

    soap_local.soap_demo_url = soap_local.soap_demo_url.replace("/soap", "/fuera")
    assert (await api.req("POST", demo, e["ta"])).status_code == 502
    soap_local.entorno = "produccion"
    assert (await api.req("POST", demo, e["ta"])).status_code == 404


async def test_catalogo_reclutadores_es_admin_y_oculta_inactivos(api):
    e = await escenario(api)
    await api.sql("UPDATE usuario SET activo = false WHERE correo = 'b@tawa.pe'")
    ruta = "/usuarios/reclutadores"
    assert (await api.req("GET", ruta, e["ta"])).status_code == 403
    r = await api.req("GET", ruta, e["adm"])
    assert r.status_code == 200, r.text
    assert r.json() == {
        "items": [{"id_reclutador": str(e["ra"]), "nombres": "Reclutadora A"}],
        "siguiente_cursor": None,
    }
