#!/bin/sh
# Healthcheck: hay un respaldo correcto de menos de 26 h (RPO <= 24 h con margen).
M=/tmp/ultimo_respaldo_ok
[ -f "$M" ] && [ $(( $(date +%s) - $(cat "$M") )) -lt 93600 ]
