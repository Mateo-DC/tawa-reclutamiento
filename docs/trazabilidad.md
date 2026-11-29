# Trazabilidad: requisito -> servicio -> componente -> prueba -> puerta
Estado: ✅ hecho · 🟡 parcial · ⬜ pendiente. Actualizado: Etapa 1, bloque 2.

| Requisito | Servicio | Componente / decision | Prueba | Puerta | Estado |
|---|---|---|---|---|---|
| RNF-03 roles, 0 accesos fuera de rol | SV-07 | `requiere_rol` + rol/`activo` leidos de la BD en cada solicitud | `test_cero_accesos_fuera_de_rol[*]`, `test_el_rol_vigente_es_el_de_la_bd_no_el_del_token`, `test_sin_token_o_token_invalido_es_401`, `test_restricciones_de_usuario` | G1 | ✅ (endpoints actuales; cada servicio nuevo debe añadir su fila a la matriz) |
| RNF-03 bloqueo tras 5 intentos, token 15 min | SV-07 | Bloqueo atomico 15 min (login y MFA), desbloqueo manual, JWT 15 min, refresco 7 d rotativo | `test_bloqueo_a_los_5_intentos_y_desbloqueo_manual_por_admin`, `test_bloqueo_expira_solo_...`, `test_mfa_incorrecto_cuenta_para_el_bloqueo`, `test_jwt_ida_y_vuelta`, `test_refresco_*` | G1 | ✅ |
| RNF-03 MFA admin | SV-07 | TOTP RFC 6238, enrolamiento, recuperacion, anti-repeticion | `test_vectores_rfc6238`, `test_primer_login_admin_exige_enrolamiento_...`, `test_login_con_mfa_y_anti_repeticion`, `test_codigo_de_recuperacion_funciona_una_sola_vez`, `test_reiniciar_mfa_obliga_a_reenrolar` | G1 | ✅ |
| RNF-04 auditoria de solo insercion | SV-07 | Migracion 0001 (privilegios + trigger) + `core.auditoria.registrar` (correlacion, IP) | `test_auditoria_rechaza_update_delete_truncate_incluso_al_propietario`, `test_rol_app_solo_inserta_y_lee_auditoria`, `test_la_auditoria_no_contiene_datos_personales_ni_secretos`, `test_eventos_de_auditoria_llevan_correlacion_e_ip` | G1 | ✅ |
| RNF-04 Argon2id, AES-256 en reposo (secretos MFA) | SV-07 | `core.seguridad`, `core.cifrado` (AES-256-GCM + AAD) | `test_argon2id_con_parametros_de_produccion`, `test_cifrado_ida_vuelta_y_aad`, `test_enrolamiento_activacion_secreto_cifrado_y_codigos` | G1 | ✅ (disco/volumen: Etapa 5) |
| RNF-03 politica de claves, no enumeracion de usuarios | SV-07 | NIST 800-63B; respuesta uniforme + hash ficticio | `test_politica_*`, `test_usuario_inexistente_e_inactivo_no_se_distinguen_de_clave_incorrecta` | G1 | ✅ |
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
