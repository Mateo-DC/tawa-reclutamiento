# Integracion continua (T10)
Workflow: `.github/workflows/ci.yml` (validado con `actionlint`). Se ejecuta en cada PR y en `main`.

| Job | Verifica | Falla si |
|---|---|---|
| `backend` | ruff, mypy estricto, pytest con PostgreSQL 17 real, cobertura, contrato OpenAPI al dia, `pip-audit` | cualquier falla; cobertura < 80 %; contrato desactualizado; vulnerabilidad conocida en dependencias de ejecucion |
| `infra` | shellcheck, `promtool` (reglas + pruebas), dashboard JSON, Nginx (TLS/cabeceras/limites + sintaxis con la imagen 1.27), `docker compose config` | cualquier falla |
| `imagenes` | build de api-core y postgres+pgBackRest, Trivy (CRITICAL/HIGH con correccion) y Trivy de configuracion del Dockerfile | vulnerabilidad CRITICAL/HIGH corregible |
| `frontend` | `npm ci`, `npm audit --audit-level=high`, lint, pruebas, build (sin efecto hasta que exista `frontend/package.json`) | cualquier falla |

## Configuracion del repositorio (no se puede versionar: hacerla en GitHub)
Settings → Branches → regla para `main`:
- Require a pull request before merging, **1 aprobacion minima** (revision por pares 100 %), descartar aprobaciones al subir cambios.
- Require status checks: `backend`, `infra`, `imagenes`, `frontend`; require branches up to date.
- Sin push directo ni force-push; incluir administradores.
- Activar Dependabot alerts y secret scanning.

## Notas
- Las acciones estan fijadas por **etiqueta de version** (`@v4`, `trivy-action@0.28.0`). Para endurecer la cadena de suministro, fijarlas por SHA de commit
  (Dependabot las mantiene). No pude verificar estas etiquetas contra GitHub desde mi entorno.
- Severidad: `pip-audit` no clasifica severidad, por eso falla ante cualquier vulnerabilidad de ejecucion; los plazos (criticas <= 7 dias, altas <= 30 dias)
  se gestionan con Dependabot + revision semanal. Trivy si filtra por severidad.
- **Este workflow aun no se ha ejecutado en GitHub.** Cada comando se ejecuto por separado en local (ver evidencias), salvo Trivy y los pasos con Docker.
