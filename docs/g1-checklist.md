# Puerta G1 — lista de verificacion (Etapa 1: Fundacion y seguridad)
Criterios de la seccion 12: **0 accesos fuera de rol · 1 restauracion exitosa · CI corriendo · linea base v1.0**.
Estado honesto: ✅ demostrado · 🟡 demostrado en parte (falta repetir en el entorno real) · ⬜ pendiente de decision/accion externa.

| Criterio | Estado | Evidencia | Falta para cerrar |
|---|---|---|---|
| 0 accesos fuera de rol | ✅ | `tests/test_rbac_estructural.py` (todo endpoint no publico exige token; un endpoint nuevo abierto rompe 3 pruebas), `test_cero_accesos_fuera_de_rol[reclutador/cliente]` (rol vs. cada endpoint de admin, 100 % rechazados y auditados), `test_el_rol_vigente_es_el_de_la_bd_no_el_del_token` | — (la matriz crece con cada servicio) |
| 1 restauracion exitosa | 🟡 | `docs/evidencias/g1/restauracion.txt` (PG 16, repositorio cifrado, replay de WAL, `pg_amcheck`, conteos iguales, auditoria inmutable, RTO de segundos) y `restauracion-guardas.txt` | Repetir con `make restauracion` en Docker/PG 17 y con repositorio externo; medir RTO con volumen representativo |
| CI corriendo | 🟡 | `.github/workflows/ci.yml` (actionlint limpio); cada comando ejecutado en local (109 pruebas, 96 %, ruff, mypy, pip-audit, promtool, nginx, shellcheck) | Primera ejecucion en GitHub; configurar proteccion de rama (`docs/ci.md`); revisar Trivy |
| Linea base v1.0 | ⬜ | `docs/arquitectura/linea-base-v1.0.md` (propuesta) | Aprobacion del patrocinador; etiquetar `v1.0.0` tras aprobarse |

## Otras verificaciones de Etapa 1
| Tema | Estado | Evidencia |
|---|---|---|
| TLS >= 1.2, HSTS, cabeceras, 429 uniforme | ✅ (nginx 1.24 local) | `evidencias/g1/nginx.txt` (21 comprobaciones). Repetir con la imagen 1.27 (el CI valida su sintaxis) |
| Alertas y dashboard | ✅ | `prometheus-reglas.txt` (7 reglas, pruebas unitarias), `prometheus-dashboard.txt` (14 consultas con datos). Probado con Prometheus 2.45 local; el compose usa v3.0.1 |
| Dashboard renderizado en Grafana | ⬜ | No se pudo abrir Grafana en mi entorno: revisar visualmente tras `make levantar` |
| `docker compose up` completo | ⬜ | No ejecutado (sin Docker): primer arranque real pendiente |

## Decisiones externas que bloquean el cierre de G1 o G5
Destino del repositorio de respaldos y custodio de la clave · certificado TLS de produccion · cifrado de disco/volumen · canal de alertas · aprobacion de la linea base.
