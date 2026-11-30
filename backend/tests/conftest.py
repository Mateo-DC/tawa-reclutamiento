import os

# Debe definirse antes de importar api_core.main (la app lee la configuracion al importarse).
os.environ.setdefault("TAWA_ENTORNO", "pruebas")
os.environ.setdefault("TAWA_BASE_DATOS_URL", "postgresql+asyncpg://nadie:nadie@127.0.0.1:1/nada")
os.environ.setdefault("TAWA_REDIS_URL", "redis://127.0.0.1:1/0")
os.environ.setdefault("TAWA_JWT_SECRETO", "secreto-de-pruebas-0123456789abcdef0123456789")
# 32 bytes en base64 (solo para pruebas)
os.environ.setdefault("TAWA_CLAVE_CIFRADO", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")
os.environ.setdefault("TAWA_CLAVE_INDICE", "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=")  # distinta de la de cifrado

import secrets  # noqa: E402

import asyncpg  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from api_core.main import app  # noqa: E402
from tests.pg_util import ROL_APP, URL_ADMIN, alembic, con_bd  # noqa: E402


@pytest.fixture
async def cliente():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://prueba") as c:
        yield c


@pytest.fixture(autouse=True)
def _limpiar_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.fixture
async def bd():
    """Base de datos efimera migrada a `head`, con el rol de la aplicacion de pruebas."""
    nombre = f"tawa_t_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(URL_ADMIN)
    await admin.execute(f"DROP ROLE IF EXISTS {ROL_APP}")
    await admin.execute(f"CREATE ROLE {ROL_APP} LOGIN PASSWORD 'app_pw'")
    await admin.execute(f"CREATE DATABASE {nombre}")
    url = con_bd(URL_ADMIN, nombre)
    r = alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    yield url, nombre
    await admin.execute(f"DROP DATABASE {nombre} WITH (FORCE)")
    await admin.execute(f"DROP ROLE IF EXISTS {ROL_APP}")
    await admin.close()


from tests.helpers_api import api  # noqa: E402,F401  (fixture compartida)
