#!/usr/bin/env bash
# Prueba de restauracion en un directorio AISLADO (nunca toca el cluster en uso). Evidencia para G1 (RNF-05).
# Pasos: restaurar ultimo respaldo + WAL -> arrancar instancia aislada -> amcheck -> comparar con el origen ->
# verificar que la auditoria sigue siendo de solo insercion -> medir RTO.
# Config: PGBACKREST_* (stanza, repo, cifrado), POSTGRES_DB, y para comparar con el origen PGHOST/PGPORT/PGUSER.
# Uso en Docker: docker compose exec -u postgres backup /scripts/probar-restauracion.sh
set -uo pipefail
S="${PGBACKREST_STANZA:-tawa}"; BD="${POSTGRES_DB:-tawa}"; DIR="${RESTORE_DIR:-/tmp/restauracion_prueba}"
PUERTO="${PUERTO_RESTAURACION:-55432}"; RTO_MAX="${RTO_MAX_SEGUNDOS:-14400}"; COMPARAR="${COMPARAR_CON_ORIGEN:-1}"
PGBIN="${PGBIN:-$(dirname "$(command -v pg_ctl || echo /usr/lib/postgresql/17/bin/pg_ctl)")}"
# La marca va fuera de $DIR: pgBackRest exige un destino vacio.
SOCK="$DIR.sock"; MARCA="$DIR.marca"; FALLAS=0; INICIO=$(date +%s)
ok()  { printf 'OK     %s\n' "$1"; }
mal() { printf 'FALLA  %s\n' "$1"; FALLAS=$((FALLAS+1)); }
q()   { "$PGBIN/psql" -X -At -h "$SOCK" -p "$PUERTO" -U "${PGUSER:-postgres}" -d "$BD" -c "$1"; }

# --- guardas: jamas restaurar sobre un cluster real ---
[[ "$(realpath -m "$DIR")" != "$(realpath -m "${PGBACKREST_PG1_PATH:-/nada}")" ]] || { echo "ABORTA: RESTORE_DIR es el cluster en uso"; exit 2; }
if [[ -e "$DIR" ]]; then
  [[ -f "$MARCA" ]] || { echo "ABORTA: $DIR existe y no es una restauracion de prueba previa"; exit 2; }
  "$PGBIN/pg_ctl" -D "$DIR" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$DIR" "$SOCK" "$MARCA"
fi
mkdir -p "$DIR" "$SOCK"; chmod 700 "$DIR" "$SOCK"; : > "$MARCA"  # el marcador autoriza a borrar este directorio la proxima vez
limpiar() { "$PGBIN/pg_ctl" -D "$DIR" -m immediate stop >/dev/null 2>&1 || true; [[ -n "${CONSERVAR:-}" ]] || rm -rf "$DIR" "$SOCK" "$MARCA"; }
trap limpiar EXIT

echo "== 1. Restauracion desde pgBackRest (stanza $S) =="
pgbackrest --stanza="$S" info | sed 's/^/   /'
T0=$(date +%s)
pgbackrest --stanza="$S" --pg1-path="$DIR" --archive-mode=off restore && ok "restore completado en $(( $(date +%s) - T0 )) s" || { mal "restore"; exit 1; }

echo "== 2. Arranque aislado y recuperacion de WAL =="
"$PGBIN/pg_ctl" -D "$DIR" -w -t 900 -l "$DIR/arranque.log" \
  -o "-p $PUERTO -c listen_addresses='' -c unix_socket_directories=$SOCK -c archive_mode=off" start >/dev/null || { mal "arranque"; tail -20 "$DIR/arranque.log"; exit 1; }
for _ in $(seq 300); do [[ "$(q 'SELECT pg_is_in_recovery()')" == "f" ]] && break; sleep 1; done
[[ "$(q 'SELECT pg_is_in_recovery()')" == "f" ]] && ok "recuperacion terminada (instancia lista para escritura)" || mal "sigue en recuperacion"

echo "== 3. Integridad fisica (amcheck) =="
if [[ -x "$PGBIN/pg_amcheck" ]]; then
  "$PGBIN/pg_amcheck" -h "$SOCK" -p "$PUERTO" -U "${PGUSER:-postgres}" -d "$BD" --install-missing >"$DIR/amcheck.log" 2>&1 && ok "pg_amcheck sin errores" || { mal "pg_amcheck"; head -10 "$DIR/amcheck.log"; }
else echo "AVISO  pg_amcheck no disponible"; fi

echo "== 4. Comparacion con el origen (conteo por tabla) =="
TABLAS=$(q "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1")
N=0
for t in $TABLAS; do
  r=$(q "SELECT count(*) FROM $t"); N=$((N+1))
  if [[ "$COMPARAR" == "1" ]]; then
    o=$("$PGBIN/psql" -X -At -d "$BD" -c "SELECT count(*) FROM $t" 2>/dev/null)
    [[ "$r" == "$o" ]] && ok "tabla $t: $r filas (origen: $o)" || mal "tabla $t: restaurada=$r origen=${o:-?}"
  else echo "INFO   tabla $t: $r filas (sin comparar)"; fi
done
[[ $N -gt 0 ]] && ok "$N tablas presentes" || mal "no hay tablas en la copia restaurada"

echo "== 5. La auditoria sigue siendo de solo insercion =="
E=$(q "UPDATE auditoria SET accion = accion" 2>&1); [[ "$E" == *"solo insercion"* ]] && ok "trigger conservado: UPDATE rechazado" || mal "UPDATE sobre auditoria NO fue rechazado: $E"

DUR=$(( $(date +%s) - INICIO ))
echo "== Resultado =="
(( DUR <= RTO_MAX )) && ok "RTO medido ${DUR} s <= ${RTO_MAX} s (RNF-05: 4 h)" || mal "RTO ${DUR} s excede ${RTO_MAX} s"
printf '{"prueba":"restauracion","resultado":"%s","rto_segundos":%s,"tablas":%s,"fallas":%s,"ts":"%s"}\n' \
  "$([[ $FALLAS -eq 0 ]] && echo OK || echo FALLA)" "$DUR" "$N" "$FALLAS" "$(date -u +%FT%TZ)"
exit "$FALLAS"
