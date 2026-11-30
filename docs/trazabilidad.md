# Trazabilidad: requisito -> servicio -> componente -> prueba -> puerta
Estado: ✅ hecho · 🟡 parcial · ⬜ pendiente. Actualizado: Etapa 2, backend (E1-E5). Resumen de puerta: `docs/g1-checklist.md`.

| Requisito | Servicio | Componente / decision | Prueba | Puerta | Estado |
|---|---|---|---|---|---|
| RNF-03 roles, 0 accesos fuera de rol | SV-07 | `requiere_rol` + rol/`activo` leidos de la BD en cada solicitud | `test_cero_accesos_fuera_de_rol[*]`, `test_el_rol_vigente_es_el_de_la_bd_no_el_del_token`, `test_sin_token_o_token_invalido_es_401`, `test_restricciones_de_usuario` | G1 | ✅ (endpoints actuales; cada servicio nuevo debe añadir su fila a la matriz) |
| RNF-03 bloqueo tras 5 intentos, token 15 min | SV-07 | Bloqueo atomico 15 min (login y MFA), desbloqueo manual, JWT 15 min, refresco 7 d rotativo | `test_bloqueo_a_los_5_intentos_y_desbloqueo_manual_por_admin`, `test_bloqueo_expira_solo_...`, `test_mfa_incorrecto_cuenta_para_el_bloqueo`, `test_jwt_ida_y_vuelta`, `test_refresco_*` | G1 | ✅ |
| RNF-03 MFA admin | SV-07 | TOTP RFC 6238, enrolamiento, recuperacion, anti-repeticion | `test_vectores_rfc6238`, `test_primer_login_admin_exige_enrolamiento_...`, `test_login_con_mfa_y_anti_repeticion`, `test_codigo_de_recuperacion_funciona_una_sola_vez`, `test_reiniciar_mfa_obliga_a_reenrolar` | G1 | ✅ |
| RNF-04 auditoria de solo insercion | SV-07 | Migracion 0001 (privilegios + trigger) + `core.auditoria.registrar` (correlacion, IP) | `test_auditoria_rechaza_update_delete_truncate_incluso_al_propietario`, `test_rol_app_solo_inserta_y_lee_auditoria`, `test_la_auditoria_no_contiene_datos_personales_ni_secretos`, `test_eventos_de_auditoria_llevan_correlacion_e_ip` | G1 | ✅ |
| RNF-04 Argon2id, AES-256 en reposo (secretos MFA) | SV-07 | `core.seguridad`, `core.cifrado` (AES-256-GCM + AAD) | `test_argon2id_con_parametros_de_produccion`, `test_cifrado_ida_vuelta_y_aad`, `test_enrolamiento_activacion_secreto_cifrado_y_codigos` | G1 | ✅ (disco/volumen: Etapa 5) |
| RNF-03 politica de claves, no enumeracion de usuarios | SV-07 | NIST 800-63B; respuesta uniforme + hash ficticio | `test_politica_*`, `test_usuario_inexistente_e_inactivo_no_se_distinguen_de_clave_incorrecta` | G1 | ✅ |
| RNF-04 sin datos personales en logs | todos | `core/logging.py` (JSON + correlacion); errores sin eco de valores | `test_log_json_con_correlacion`, `test_error_validacion_no_devuelve_valor_recibido` | G1 | ✅ |
| RNF-04 TLS >= 1.2, cabeceras de seguridad | Nginx | Plantilla `infra/nginx/templates` (TLS 1.2/1.3, HSTS, CSP, redireccion HTTP->HTTPS) | `infra/nginx/probar-nginx.sh` (21 comprobaciones; `evidencias/g1/nginx.txt`) | G1 | ✅ en nginx 1.24 local; 🟡 repetir con la imagen 1.27 (CI valida sintaxis) |
| RNF-03 limite de fuerza bruta por IP | Nginx | `limit_req` 30/min en `/api/v1/auth/` + 429 uniforme | `probar-nginx.sh` (ráfaga -> 429, trafico normal sin 429) | G1 | ✅ |
| RNF-05 disponibilidad / health | transversal | `GET /api/v1/salud` (BD + Redis, 503 si falla) | `test_salud_*` | G1 | ✅ |
| RNF-05 RPO <= 24 h, RTO <= 4 h, respaldo cifrado | backup | pgBackRest: WAL continuo (RPO de minutos), full semanal + diff diario, AES-256; `probar-restauracion.sh` | `evidencias/g1/restauracion.txt` (+ `restauracion-guardas.txt`) | G1 | 🟡 probado en PG16 sin Docker, repositorio local; falta repo externo y medir RTO con volumen real |
| RNF-06 / PA-05 contrato OpenAPI 3.1 (contract-first) | api-core | `docs/contratos/openapi.json` versionado + `scripts/exportar_openapi.py` | `test_contrato.py` (coincide con el codigo, valido 3.1, seguridad declarada), `test_openapi_es_3_1_y_documenta_salud` | G1 | ✅ |
| RNF-03 todo endpoint nuevo nace protegido | api-core | Lista explicita `PUBLICAS` en la prueba estructural | `test_rbac_estructural.py` (mutacion verificada: un endpoint abierto rompe 3 pruebas) | G1 | ✅ |
| PA-04 seguridad por diseño | infra | Dos roles BD, red interna, secretos solo por entorno, `/metrics` interno | `test_sin_deriva_...`, validacion manual init+migracion | G1 | ✅ |
| PA-06 modularidad | api-core | Modulo por servicio (`identidad`, `salud`, ...) | — | G1 | ✅ |
| PA-08 trazabilidad y versionado | repo | Alembic versionado, ADR-001, lockfiles, CHANGELOG | `alembic check` en pruebas | G1 | ✅ |
| §14 observabilidad: p95, errores, tamano BD, alertas de disponibilidad | api-core, Prometheus, Grafana | Metricas HTTP + `bd_disponible`/`bd_tamano_bytes`; 7 reglas; dashboard provisionado | `test_metricas_*`, `promtool test rules` (`evidencias/g1/prometheus-reglas.txt`), `validar_dashboard.py` (`prometheus-dashboard.txt`) | G1 | ✅ (sin render en Grafana ni canal de alertas); ⬜ metricas de Celery (Etapa 3) |
| §10 CI (lint, pruebas, cobertura, pip-audit, npm audit, Trivy, OpenAPI) | CI | `.github/workflows/ci.yml` (4 jobs), Dependabot, plantilla de PR con DoD | `actionlint` limpio; comandos ejecutados en local | G1 | 🟡 falta primera ejecucion en GitHub y proteccion de rama (`docs/ci.md`) |

## Etapa 2 · Gestión de vacantes y demostración SOA
| Requisito | Servicio | Componente / decision | Prueba | Puerta | Estado |
|---|---|---|---|---|---|
| RF-01 gestion de vacantes (crear, editar, asignar, estados) / PN-01 | SV-01 | `vacantes/` + maquina de estados pura; reasignacion solo admin | `test_vacantes.py` (23), `test_matriz_completa_de_transiciones` (16 pares), `test_etapa2_unitarias.py` | G2 | ✅ backend |
| RF-01 clientes (alta, edicion, activacion) | SV-01 | `clientes/`, RUC con digito verificador | `test_clientes.py` (6), `test_ruc_*` | G2 | ✅ backend |
| RNF-03 aislamiento por cliente / rol | SV-01 | Visibilidad por rol, 404 indistinguible, filtros que no amplian | `test_matriz_de_visibilidad`, `test_los_filtros_no_amplian_la_visibilidad`, `test_listado_aislado_por_cliente`, `test_rbac_estructural` (25 operaciones) | G2 | ✅ |
| RNF-03 integridad concurrente | SV-01 | `version` + `FOR UPDATE` | `test_la_edicion_espera_al_bloqueo_y_no_pisa_cambios_ajenos` (mutacion verificada) | G2 | ✅ |
| RF-03 (parcial) importacion por archivo | SV-03* | `postulaciones/` (lectura segura, validacion, reutilizacion sin fusion) | `test_importacion.py` (17), `test_archivos.py` (17) | G2 | ✅ backend (*dedup difusa: Etapa 3) |
| RNF-04 DNI/correo cifrados + indice ciego, payload minimo, DNI revelado auditado | SV-03* | AES-256-GCM + HMAC; lista blanca | `test_importa_cifra_y_no_filtra_datos_personales`, `test_revelar_dni_esta_restringido_y_auditado`, `test_indice_ciego_*` | G2 | ✅ |
| Seguridad de carga de archivos | SV-03* | zip-bomb, macros, bomba XML, extension/contenido | `test_archivos.py` (mutacion de defusedxml verificada) | G2 | ✅ |
| Importar 1 000 postulaciones <= 2 min | SV-03* | Consultas por lote + insercion masiva | `test_rendimiento_1000_postulaciones_...` (0,55 s en el entorno de pruebas) | G2/G3 | ✅ (repetir con Locust en G4) |
| OpenAPI v1 | api-core | `docs/contratos/openapi.json` (28 rutas, versión 1.0.0) | `test_contrato.py` | G2 | ✅ |
| RNF-01 publicar en ≤ 3 pasos / ≤ 3 min; SUS | Frontend | Nueva vacante → Guardar borrador → Publicar en el portal | [Demostración](demo-soa.md) | G2/G5 | 🟡 Flujo implementado. Pendiente la aceptación de tiempos con usuarios y SUS |
| RNF-03 acceso, MFA y RBAC | SV-07 + Angular | Guards, una sola rotación concurrente, interfaz por rol | `frontend/src/api.spec.ts` y `test_sv07.py` | G2 | ✅ |
| RF-03 (parcial) importación desde interfaz | SV-03* + Angular | Validación previa, plantilla CSV e informe | `test_importacion.py` y [demostración](demo-soa.md) | G2 | ✅ |
| Difusión SOAP simulada | SV-01 + adaptador SOAP | HTTP REST a SOAP 1.1, referencia por versión de vacante y correlación | `test_demo_soa.py` y [demostración](demo-soa.md) | Demo | ✅ |

## Seguimiento y datos de demostración

| Alcance | Implementación | Evidencia |
|---|---|---|
| Seguimiento de postulaciones | Cambio de etapa vía REST y desde la SPA. La API valida etapa actual, vacante en proceso y visibilidad por rol | `test_etapas_postulacion.py` |
| Carga de datos de prueba | Comando Compose manual, cuentas aisladas para dos empresas y datos ficticios de reclutamiento | `test_sembrar_demo.py` y [recorrido de demo](demo-soa.md#datos-listos-para-probar) |
