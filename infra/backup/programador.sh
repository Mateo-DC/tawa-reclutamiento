#!/usr/bin/env bash
# Programador de respaldos pgBackRest. Un full semanal (RESPALDO_DIA_FULL, 0=domingo) y diferenciales el resto de dias,
# a la hora RESPALDO_HORA (zona horaria TZ). Toda la configuracion de pgBackRest llega por variables PGBACKREST_*.
set -uo pipefail
S="${PGBACKREST_STANZA:-tawa}"; HORA="${RESPALDO_HORA:-02:00}"; DIA_FULL="${RESPALDO_DIA_FULL:-0}"
MARCA=/tmp/ultimo_respaldo_ok

# Al detenerse (docker stop => SIGTERM) se termina a los procesos hijos: no quedan respaldos huerfanos reteniendo el bloqueo.
trap 'trap - TERM INT; log INFO "senal de parada recibida"; pkill -TERM -P $$ 2>/dev/null; exit 143' TERM INT

log() { printf '{"ts":"%s","servicio":"backup","nivel":"%s","mensaje":"%s"}\n' "$(date -u +%FT%TZ)" "$1" "$2"; }

respaldar() {  # $1 = full|diff
  local intento
  for intento in 1 2 3; do
    if pgbackrest --stanza="$S" --type="$1" --start-fast backup; then
      date +%s > "$MARCA"; log INFO "respaldo $1 completado"; return 0
    fi
    log ERROR "respaldo $1 fallo (intento $intento/3); reintento en 15 min"; sleep 900 & wait $!
  done
  return 1
}

log INFO "esperando a PostgreSQL"
until pg_isready -q -h "${PGHOST:-/var/run/postgresql}"; do sleep 3; done

pgbackrest --stanza="$S" stanza-create || { log ERROR "stanza-create fallo"; exit 1; }
pgbackrest --stanza="$S" check || { log ERROR "check fallo: el archivado de WAL no funciona"; exit 1; }

if ! pgbackrest --stanza="$S" info --output=json | grep -q '"backup":\[{'; then
  log INFO "sin respaldos previos: full inicial"; respaldar full || log ERROR "full inicial fallo"
fi

while true; do
  ahora=$(date +%s); objetivo=$(date -d "today $HORA" +%s)
  (( objetivo <= ahora )) && objetivo=$(date -d "tomorrow $HORA" +%s)
  log INFO "proximo respaldo a las $HORA (en $((objetivo - ahora)) s)"
  sleep $((objetivo - ahora)) & wait $!
  if [[ "$(date +%w)" == "$DIA_FULL" ]]; then tipo="full"; else tipo="diff"; fi
  respaldar "$tipo" || log ERROR "respaldo del dia agoto los reintentos"
done
