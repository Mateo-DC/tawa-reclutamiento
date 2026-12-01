# Portal de Gestion y Analisis de Reclutamiento - Tawa Consulting

Portal complementario a Workin (no lo reemplaza). Especificacion: ver documento de implementacion (fuente de verdad).
**Estado:** Etapa 2 implementada con un flujo demostrativo de SOA. Consulta [la guía de demostración](docs/demo-soa.md) y [la verificación de G2](docs/g2-checklist.md).

## Arranque (desarrollo)

```bash
cp infra/.env.example infra/.env        # complete los secretos (openssl rand -hex 24)
make levantar                            # genera certificado de DESARROLLO y hace docker compose up -d --build
curl -k https://localhost:8443/api/v1/salud  # {"estado":"ok",...}   (http://localhost:8080 redirige a HTTPS)
```

- Primer administrador (sin contrasenas por defecto):
  ```bash
  read -rs C; docker compose -f infra/docker-compose.yml --env-file infra/.env run --rm \
    -e TAWA_ADMIN_CORREO=admin@tu-dominio.pe -e TAWA_ADMIN_CLAVE="$C" api-core python -m api_core.identidad.cli crear-admin
  ```
  En su primer login el admin enrola el MFA (`/auth/mfa/enrolar` -> `/auth/mfa/activar`) y guarda los codigos de recuperacion.
- Portal Angular: https://localhost:8443/ · API/Swagger: https://localhost:8443/api/v1/docs · Grafana: http://127.0.0.1:3000 · Prometheus: http://127.0.0.1:9090
- Orden de arranque: postgres -> `migrar` (rol migrador, termina) -> api-core (rol app) -> nginx. Nginx incluye la compilación Angular. El servicio `backup` arranca tras postgres.
- Produccion: certificado real en `infra/nginx/certs/`, `NGINX_HSTS_MAX_AGE=31536000`, repositorio de respaldos externo (`docs/operacion-respaldos.md`).

## Cuentas y datos de prueba

```bash
docker compose -f infra/docker-compose.yml --env-file infra/.env run --rm --build sembrar-demo
```

El comando prepara dos empresas, cuatro vacantes, tres postulaciones y cinco cuentas. Consulta [la tabla de cuentas y variables](docs/demo-soa.md#datos-listos-para-probar).

## Desarrollo local sin Docker

```bash
python3.12 -m venv backend/.venv && . backend/.venv/bin/activate && make instalar
export TAWA_TEST_PG_URL=postgresql://postgres:CLAVE@127.0.0.1:5432/postgres   # opcional: activa pruebas de integracion
make lint tipos pruebas auditar
```

## Estructura

`backend/api_core` (modulos por servicio) · `backend/migraciones` (Alembic) · `frontend/` (Angular 22) · `infra/` (incluye el adaptador SOAP de demostración) · `docs/` (trazabilidad, ADR, contratos, operacion, evidencias G1, PARCHES) · `scripts/` · `.github/` (CI).
Actualizaciones posteriores: ver `docs/PARCHES.md`.

| Cuenta                          | Variable opcional en `infra/.env` |
| ------------------------------- | --------------------------------- |
| `admin@demo.example.org`        | `TAWA_DEMO_ADMIN_CLAVE`           |
| `reclutador-a@demo.example.org` | `TAWA_DEMO_RECLUTADOR_A_CLAVE`    |
| `reclutador-b@demo.example.org` | `TAWA_DEMO_RECLUTADOR_B_CLAVE`    |
| `cliente-a@demo.example.org`    | `TAWA_DEMO_CLIENTE_A_CLAVE`       |
| `cliente-b@demo.example.org`    | `TAWA_DEMO_CLIENTE_B_CLAVE`       |
