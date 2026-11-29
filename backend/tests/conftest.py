import os

# Debe definirse antes de importar api_core.main (la app lee la configuracion al importarse).
os.environ.setdefault("TAWA_ENTORNO", "pruebas")
os.environ.setdefault("TAWA_BASE_DATOS_URL", "postgresql+asyncpg://nadie:nadie@127.0.0.1:1/nada")
os.environ.setdefault("TAWA_REDIS_URL", "redis://127.0.0.1:1/0")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from api_core.main import app  # noqa: E402


@pytest.fixture
async def cliente():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://prueba") as c:
        yield c


@pytest.fixture(autouse=True)
def _limpiar_overrides():
    yield
    app.dependency_overrides.clear()
