#!/bin/sh
# Se ejecuta una sola vez al inicializar el volumen. Separa roles (RNF-03/04):
#   tawa_migrador: propietario del esquema; solo lo usa la tarea 'migrar'.
#   tawa_app:      rol de la aplicacion; privilegios minimos (la migracion le otorga permisos por tabla).
set -eu
psql -v ON_ERROR_STOP=1 -v app_pw="$TAWA_APP_CLAVE" -v mig_pw="$TAWA_MIGRADOR_CLAVE" \
     -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE tawa_migrador LOGIN PASSWORD :'mig_pw';
CREATE ROLE tawa_app LOGIN PASSWORD :'app_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
SELECT format('ALTER DATABASE %I OWNER TO tawa_migrador', current_database()) \gexec
ALTER SCHEMA public OWNER TO tawa_migrador;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO tawa_app', current_database()) \gexec
SQL
