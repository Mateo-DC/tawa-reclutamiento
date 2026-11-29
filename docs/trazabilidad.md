# Trazabilidad: requisito -> servicio -> componente -> prueba -> puerta
Estado: ✅ hecho · 🟡 parcial · ⬜ pendiente. Actualizado: Etapa 1, bloque 1.

| Requisito | Servicio | Componente / decision | Prueba | Puerta | Estado |
|---|---|---|---|---|---|
| RNF-03 roles, 0 accesos fuera de rol | SV-07 | Tabla `usuario` con `rol` + CHECK; RBAC por endpoint (T6) | `test_restricciones_de_usuario` | G1 | 🟡 |
| RNF-03 bloqueo tras 5 intentos, token 15 min | SV-07 | Columnas `intentos_fallidos`, `bloqueado_hasta` (T5 implementa logica) | — | G1 | 🟡 |
| RNF-03 MFA admin | SV-07 | Columnas `mfa_activo`, `secreto_mfa` (T6) | — | G1 | 🟡 |
| RNF-04 auditoria de solo insercion | SV-07 | Migracion 0001: privilegios + trigger | `test_auditoria_rechaza_update_delete_truncate_incluso_al_propietario`, `test_rol_app_solo_inserta_y_lee_auditoria` | G1 | ✅ (modelo/BD); 🟡 servicio de auditoria (T7) |
| RNF-04 sin datos personales en logs | todos | `core/logging.py` (JSON + correlacion); errores sin eco de valores | `test_log_json_con_correlacion`, `test_error_validacion_no_devuelve_valor_recibido` | G1 | ✅ |
| RNF-04 TLS, cabeceras de seguridad | Nginx | Cabeceras listas; TLS en T8 | — | G1 | 🟡 |
| RNF-05 disponibilidad / health | transversal | `GET /api/v1/salud` (BD + Redis, 503 si falla) | `test_salud_*` | G1 | ✅ |
| RNF-05 RPO/RTO, respaldo | backup | pgBackRest (T11) | — | G1 | ⬜ |
| RNF-06 OpenAPI 3.1 | api-core | OpenAPI auto-generado en `/api/v1/openapi.json` | `test_openapi_es_3_1_y_documenta_salud` | G1 | ✅ |
| PA-04 seguridad por diseño | infra | Dos roles BD, red interna, secretos solo por entorno, `/metrics` interno | `test_sin_deriva_...`, validacion manual init+migracion | G1 | ✅ |
| PA-06 modularidad | api-core | Modulo por servicio (`identidad`, `salud`, ...) | — | G1 | ✅ |
| PA-08 trazabilidad y versionado | repo | Alembic versionado, ADR-001, lockfiles, CHANGELOG | `alembic check` en pruebas | G1 | ✅ |
| §14 observabilidad | api-core | Metricas Prometheus + datasource Grafana (panel en T9) | `test_metricas_expuestas` | G1 | 🟡 |
| §10 CI (lint, pruebas, cobertura, audit, Trivy) | CI | GitHub Actions (T10) | — | G1 | ⬜ (lint/tipos/pruebas/pip-audit ya pasan en local) |
