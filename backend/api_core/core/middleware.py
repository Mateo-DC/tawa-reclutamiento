"""Correlacion de solicitudes y metricas Prometheus (seccion 14)."""

import re
import time
import uuid

from prometheus_client import Counter, Histogram
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from api_core.core.logging import correlacion_id

SOLICITUDES = Counter(
    "http_solicitudes_total", "Solicitudes HTTP", ["metodo", "ruta", "estado"]
)
LATENCIA = Histogram(
    "http_latencia_segundos",
    "Latencia HTTP",
    ["metodo", "ruta"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 10),
)
_VALIDO = re.compile(r"^[A-Za-z0-9\-_.]{8,64}$")


class MiddlewareObservabilidad(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        entrante = request.headers.get("X-Correlation-ID", "")
        cid = entrante if _VALIDO.match(entrante) else uuid.uuid4().hex
        token = correlacion_id.set(cid)
        inicio = time.perf_counter()
        estado = 500
        try:
            respuesta = await call_next(request)
            estado = respuesta.status_code
            respuesta.headers["X-Correlation-ID"] = cid
            return respuesta
        finally:
            # Plantilla de ruta (no la URL real): evita cardinalidad alta y fuga de identificadores.
            ruta = getattr(request.scope.get("route"), "path", "no_encontrada")
            if ruta != "/metrics":
                SOLICITUDES.labels(request.method, ruta, str(estado)).inc()
                LATENCIA.labels(request.method, ruta).observe(
                    time.perf_counter() - inicio
                )
            correlacion_id.reset(token)
