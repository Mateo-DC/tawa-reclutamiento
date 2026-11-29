# Linea base de arquitectura v1.0 — PROPUESTA (pendiente de aprobacion en la puerta G1)
Una vez aprobada, solo cambia por solicitud aprobada (seccion 15). Hasta entonces es un borrador.

## 1. Alcance de la linea base (AT-1, semanas 1-4)
Plataforma base y seguridad: borde TLS, `api-core` (SV-07 completo), PostgreSQL, Redis, observabilidad, respaldos y CI.
SV-01 a SV-06 y SV-08 se construyen sobre esta base en las Etapas 2-4.

## 2. Componentes y versiones
| Componente | Version | Notas |
|---|---|---|
| Python / FastAPI / Pydantic / SQLAlchemy / Alembic | 3.12 / 0.165 / 2.14 / 2.1 / 1.20 | fijadas en `backend/requirements.txt` |
| PostgreSQL + pgBackRest | 17 (+ pgBackRest de Debian) | imagen `infra/postgres/Dockerfile`; extensiones `pgcrypto`, `pg_trgm` |
| Redis | 7 | contraseña obligatoria; aun sin uso funcional (Celery: Etapa 3) |
| Nginx | 1.27 | TLS 1.2/1.3, plantillas `envsubst` |
| Prometheus / Grafana | v3.0.1 / 11.4.0 | alertas como reglas; dashboard provisionado |
Imagenes fijadas por etiqueta; **pendiente fijarlas por digest** antes de produccion.

## 3. Contratos
- REST: `docs/contratos/openapi.json` (OpenAPI 3.1, 13 rutas / 14 operaciones), regenerado con `scripts/exportar_openapi.py` y verificado en CI.
- SOAP/WSDL (SV-08): Etapa 3.

## 4. Modelo de datos (migraciones 0001-0002)
`usuario`, `reclutador`, `auditoria` (solo insercion), `token_refresco`, `codigo_recuperacion_mfa`. Roles de BD: `tawa_migrador` (DDL) y `tawa_app` (DML minimo).
Extensiones del modelo respecto a la especificacion (aprobadas en la confirmacion del bloque 1): campos de bloqueo y MFA en `usuario`, tabla `token_refresco`.

## 5. Controles de seguridad vigentes
Argon2id; JWT 15 min + refresco rotativo; MFA TOTP admin; bloqueo 5 intentos; RBAC con rol leido de la BD; auditoria inmutable (privilegios + trigger);
AES-256-GCM para secretos MFA; TLS >= 1.2 + HSTS; limites de peticiones; cabeceras de seguridad; secretos solo por entorno; red interna sin salida;
respaldos cifrados AES-256; CI con pip-audit y Trivy.

## 6. Decisiones (ADR)
ADR-001 base · ADR-002 identidad y sesiones · ADR-003 borde, observabilidad y respaldos.

## 7. Riesgos y deuda conocidos al cierre de la Etapa 1
| # | Riesgo / pendiente | Mitigacion / responsable |
|---|---|---|
| 1 | Repositorio de respaldos en el mismo servidor | Definir S3/SFTP externo (supuesto 9) — patrocinador/infraestructura |
| 2 | Certificado TLS de produccion y cifrado de disco/volumen | Supuestos 7 y 8 — antes de G5 |
| 3 | Sin canal de notificacion de alertas | Definir contacto/canal — patrocinador |
| 4 | Rotacion de `TAWA_CLAVE_CIFRADO` invalida los MFA | Versionado de clave (backlog Etapa 2) |
| 5 | Imagenes sin fijar por digest; acciones de CI sin fijar por SHA | Antes de produccion (Dependabot) |
| 6 | Un superusuario de BD aun puede alterar `auditoria` | Replicar auditoria a almacenamiento externo (post-G1) |
| 7 | No verificado con Docker / PG 17 / GitHub Actions reales | Ver `docs/g1-checklist.md` |
