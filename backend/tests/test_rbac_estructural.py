"""G1 / RNF-03 'cero accesos fuera de rol', garantia ESTRUCTURAL: cualquier endpoint nuevo nace protegido.

Recorre TODAS las rutas registradas. Si un PR agrega un endpoint sin autenticacion, esta prueba falla hasta que
alguien lo declare explicitamente en PUBLICAS (decision visible en la revision por pares).
No requiere base de datos: el rechazo 401 ocurre antes de cualquier consulta.
"""

import re
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from api_core.main import crear_app

PUBLICAS = {
    ("GET", "/api/v1/salud"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/mfa/enrolar"),  # protegidos por token de preautenticacion (tipo verificado)
    ("POST", "/api/v1/auth/mfa/activar"),
    ("POST", "/api/v1/auth/mfa/verificar"),
}
# Rutas planas fuera del esquema OpenAPI, revisadas: documentacion y metricas (esta ultima solo red interna; Nginx 404).
FUERA_DE_ESQUEMA = {"/api/v1/openapi.json", "/api/v1/docs", "/api/v1/redoc", "/docs/oauth2-redirect", "/metrics"}
_app = crear_app()
_METODOS = {"get", "post", "put", "patch", "delete"}


def _operaciones() -> list[tuple[str, str]]:
    """Fuente de verdad: el esquema OpenAPI (FastAPI >= 0.16x ya no aplana las rutas de los routers en app.routes)."""
    return sorted((m.upper(), ruta) for ruta, ops in _app.openapi()["paths"].items() for m in ops if m in _METODOS)


def test_hay_operaciones_que_verificar():
    assert len(_operaciones()) >= 14


def test_no_hay_rutas_planas_fuera_de_esquema_desconocidas():
    planas = {r.path for r in _app.routes if hasattr(r, "path")}
    assert planas <= FUERA_DE_ESQUEMA, f"Rutas no documentadas ni revisadas: {planas - FUERA_DE_ESQUEMA}"


@pytest.mark.parametrize(("metodo", "ruta"), [o for o in _operaciones() if o not in PUBLICAS])
async def test_toda_operacion_no_publica_exige_autenticacion(metodo, ruta):
    url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), ruta)
    async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://p") as c:
        sin_token = await c.request(metodo, url, json={})
        basura = await c.request(metodo, url, json={}, headers={"Authorization": "Bearer no.es.un.jwt"})
    assert sin_token.status_code == 401, f"{metodo} {ruta} respondio {sin_token.status_code} sin token"
    assert basura.status_code == 401


def test_la_lista_de_publicas_no_tiene_entradas_obsoletas():
    assert PUBLICAS <= set(_operaciones()), "PUBLICAS referencia operaciones que ya no existen"
