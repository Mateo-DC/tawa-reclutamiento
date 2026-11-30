#!/usr/bin/env python3
"""Exporta el contrato OpenAPI 3.1 de api-core a docs/contratos/openapi.json (contract-first, PA-05/PA-08).

Uso:  python scripts/exportar_openapi.py            # regenera el archivo
      python scripts/exportar_openapi.py --verificar  # falla si el contrato versionado no coincide con el codigo
"""
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))
for k, v in {  # valores ficticios: solo para poder importar la app (no se conecta a nada)
    "TAWA_BASE_DATOS_URL": "postgresql+asyncpg://x:x@127.0.0.1:1/x",
    "TAWA_JWT_SECRETO": "x" * 40,
    "TAWA_CLAVE_CIFRADO": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
    "TAWA_CLAVE_INDICE": "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=",
}.items():
    os.environ.setdefault(k, v)

from api_core.main import crear_app  # noqa: E402

DESTINO = RAIZ / "docs" / "contratos" / "openapi.json"


def generar() -> str:
    return json.dumps(crear_app().openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    texto = generar()
    if "--verificar" in sys.argv:
        if not DESTINO.exists() or DESTINO.read_text(encoding="utf-8") != texto:
            sys.exit("El contrato docs/contratos/openapi.json no coincide con el codigo. Ejecute: python scripts/exportar_openapi.py")
        print("Contrato OpenAPI al dia.")
    else:
        DESTINO.write_text(texto, encoding="utf-8")
        print(f"Contrato escrito en {DESTINO}")
