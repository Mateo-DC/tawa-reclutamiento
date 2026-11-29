from starlette.requests import Request

from api_core.core.config import obtener_configuracion
from api_core.identidad.dependencias import ip_cliente


def _req(par: str | None, xff: str | None = None) -> Request:
    cab = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": cab, "client": (par, 1234) if par else None})


def _cfg(monkeypatch, proxies: str):
    monkeypatch.setenv("TAWA_PROXIES_CONFIABLES", proxies)
    obtener_configuracion.cache_clear()
    return obtener_configuracion()


def test_xff_solo_si_el_par_es_proxy_confiable(monkeypatch):
    cfg = _cfg(monkeypatch, "172.16.0.0/12, 10.0.0.0/8")
    assert ip_cliente(_req("172.20.0.5", "203.0.113.9"), cfg) == "203.0.113.9"
    assert ip_cliente(_req("198.51.100.7", "203.0.113.9"), cfg) == "198.51.100.7"  # suplantacion ignorada
    assert ip_cliente(_req("172.20.0.5"), cfg) == "172.20.0.5"
    assert ip_cliente(_req("172.20.0.5", "no-es-ip"), cfg) == "172.20.0.5"
    assert ip_cliente(_req(None), cfg) is None
    obtener_configuracion.cache_clear()


def test_sin_proxies_configurados_nunca_confia_en_xff(monkeypatch):
    cfg = _cfg(monkeypatch, "")
    assert ip_cliente(_req("172.20.0.5", "203.0.113.9"), cfg) == "172.20.0.5"
    obtener_configuracion.cache_clear()
