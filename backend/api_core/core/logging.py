"""Logs JSON con identificador de correlacion. No se registran datos personales (RNF-04)."""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

correlacion_id: ContextVar[str] = ContextVar("correlacion_id", default="-")

_ESTANDAR = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {
    "message",
    "asctime",
}


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        datos = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "nivel": record.levelname,
            "logger": record.name,
            "mensaje": record.getMessage(),
            "correlacion_id": correlacion_id.get(),
        }
        datos.update({k: v for k, v in record.__dict__.items() if k not in _ESTANDAR})
        if record.exc_info:
            datos["excepcion"] = self.formatException(record.exc_info)
        return json.dumps(datos, ensure_ascii=False, default=str)


def configurar_logging(nivel: str = "INFO") -> None:
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(FormatoJson())
    raiz = logging.getLogger()
    raiz.handlers[:] = [manejador]
    raiz.setLevel(nivel.upper())
    for nombre in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "gunicorn.error",
        "gunicorn.access",
    ):
        lg = logging.getLogger(nombre)
        lg.handlers[:] = []
        lg.propagate = True
