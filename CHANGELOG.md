# Changelog
Formato: [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) · Versionado semantico.

## [Sin liberar] - Etapa 1, bloque 1 (T1-T4)
### Agregado
- Estructura del repositorio, convenciones (ruff, mypy estricto, pre-commit) y lockfiles de dependencias.
- `infra/docker-compose.yml`: nginx, api-core, postgres 17, redis, prometheus, grafana + tarea unica `migrar`.
- Esqueleto FastAPI modular: configuracion por entorno, errores `{codigo, mensaje, detalle}`, logs JSON con
  correlacion, metricas Prometheus (`/metrics`, solo red interna), `GET /api/v1/salud`.
- SQLAlchemy 2 asincrono + Alembic. Migracion `0001`: `usuario`, `reclutador`, `auditoria`.
- Auditoria de solo insercion: privilegios minimos del rol de la app + trigger (UPDATE/DELETE/TRUNCATE).
- Separacion de roles de BD: `tawa_migrador` (propietario) y `tawa_app` (minimo privilegio).
- Pruebas: 23 (unitarias + integracion con PostgreSQL real), cobertura 96 %.
