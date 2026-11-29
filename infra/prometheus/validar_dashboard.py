#!/usr/bin/env python3
"""Ejecuta cada expresion PromQL del dashboard contra un Prometheus real y verifica que sea valida.
Uso: validar_dashboard.py [URL_PROMETHEUS] [--exigir-datos]   (por defecto http://127.0.0.1:9090)
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith("--")]
base = args[0] if args else "http://127.0.0.1:9090"
exigir = "--exigir-datos" in sys.argv
tablero = json.loads((Path(__file__).parent.parent / "grafana/dashboards/api.json").read_text())
fallas = 0
for panel in tablero["panels"]:
    for t in panel["targets"]:
        url = f"{base}/api/v1/query?" + urllib.parse.urlencode({"query": t["expr"]})
        r = json.load(urllib.request.urlopen(url, timeout=10))  # noqa: S310
        ok = r["status"] == "success"
        n = len(r["data"]["result"]) if ok else 0
        estado = "OK    " if ok and (n > 0 or not exigir) else "FALLA "
        fallas += estado.strip() == "FALLA"
        print(f"{estado} [{panel['title'][:38]:38}] series={n}  {t['expr'][:70]}")
print("\nTODAS LAS CONSULTAS VALIDAS" if not fallas else f"\n{fallas} consulta(s) con problemas")
sys.exit(1 if fallas else 0)
