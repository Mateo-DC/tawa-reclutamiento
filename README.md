# Portal de Gestion y Analisis de Reclutamiento - Tawa Consulting
Portal complementario a Workin (no lo reemplaza). Especificacion: ver documento de implementacion (fuente de verdad).
**Estado:** Etapa 1, bloques 1-2 (T1-T7). Pendiente: TLS (T8), paneles (T9), CI (T10), respaldos (T11), pruebas G1 (T12).

## Arranque (desarrollo)
```bash
cp infra/.env.example infra/.env        # complete los secretos (openssl rand -hex 24)
make levantar                            # docker compose up -d --build
curl http://localhost:8080/api/v1/salud  # {"estado":"ok",...}
```
- Primer administrador (sin contrasenas por defecto):
  ```bash
  read -rs C; docker compose -f infra/docker-compose.yml --env-file infra/.env run --rm \
    -e TAWA_ADMIN_CORREO=admin@tu-dominio.pe -e TAWA_ADMIN_CLAVE="$C" api-core python -m api_core.identidad.cli crear-admin
  ```
  En su primer login el admin enrola el MFA (`/auth/mfa/enrolar` -> `/auth/mfa/activar`) y guarda los codigos de recuperacion.
- API/Swagger: http://localhost:8080/api/v1/docs · Grafana: http://127.0.0.1:3000 · Prometheus: http://127.0.0.1:9090
- Orden de arranque: postgres -> `migrar` (rol migrador, termina) -> api-core (rol app) -> nginx.

## Desarrollo local sin Docker
```bash
python3.12 -m venv backend/.venv && . backend/.venv/bin/activate && make instalar
export TAWA_TEST_PG_URL=postgresql://postgres:CLAVE@127.0.0.1:5432/postgres   # opcional: activa pruebas de integracion
make lint tipos pruebas auditar
```
## Estructura
`backend/api_core` (modulos por servicio) · `backend/migraciones` (Alembic) · `infra/` · `docs/` (trazabilidad, ADR, PARCHES).
Actualizaciones posteriores: ver `docs/PARCHES.md`.
