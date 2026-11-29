"""Utilidades para pruebas de integracion con PostgreSQL real (TAWA_TEST_PG_URL = superusuario)."""

import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

URL_ADMIN = os.environ.get("TAWA_TEST_PG_URL")
RAIZ = Path(__file__).resolve().parents[1]
ROL_APP = "tawa_app_test"


def con_bd(url: str, bd: str, usuario: str | None = None, clave: str | None = None) -> str:
    p = urlsplit(url)
    host = p.hostname or "127.0.0.1"
    cred = ""
    if usuario:
        cred = f"{usuario}:{clave}@" if clave else f"{usuario}@"
    elif p.username:
        cred = f"{p.username}:{p.password}@" if p.password else f"{p.username}@"
    netloc = f"{cred}{host}" + (f":{p.port}" if p.port else "")
    return urlunsplit((p.scheme, netloc, f"/{bd}", "", ""))


def alembic(bd_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    entorno = {
        **os.environ,
        "TAWA_BD_MIGRACION_URL": bd_url.replace("postgresql://", "postgresql+asyncpg://"),
        "TAWA_BD_ROL_APP": ROL_APP,
    }
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
