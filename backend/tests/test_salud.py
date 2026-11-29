from api_core.core.db import obtener_sesion
from api_core.main import app
from api_core.salud.router import obtener_redis


class _SesionOk:
    async def execute(self, *_a, **_k):
        return None


class _SesionRota:
    async def execute(self, *_a, **_k):
        raise ConnectionError("bd caida")


class _RedisOk:
    async def ping(self):
        return True


class _RedisRoto:
    async def ping(self):
        raise ConnectionError("redis caido")


def _forzar(sesion, redis):
    async def _s():
        yield sesion

    async def _r():
        yield redis

    app.dependency_overrides[obtener_sesion] = _s
    app.dependency_overrides[obtener_redis] = _r


async def test_salud_ok(cliente):
    _forzar(_SesionOk(), _RedisOk())
    r = await cliente.get("/api/v1/salud")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "ok"
    assert cuerpo["componentes"] == {"base_datos": "ok", "redis": "ok"}


async def test_salud_bd_caida_devuelve_503(cliente):
    _forzar(_SesionRota(), _RedisOk())
    r = await cliente.get("/api/v1/salud")
    assert r.status_code == 503
    assert r.json()["componentes"]["base_datos"] == "falla"
    assert r.json()["estado"] == "degradado"


async def test_salud_redis_caido_devuelve_503(cliente):
    _forzar(_SesionOk(), _RedisRoto())
    r = await cliente.get("/api/v1/salud")
    assert r.status_code == 503
    assert r.json()["componentes"]["redis"] == "falla"
