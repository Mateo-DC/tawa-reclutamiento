# Changelog
Formato: [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) · Versionado semantico.

## [Sin liberar] - Etapa 1, bloque 2 (T5-T7): SV-07 Identidad y acceso
### Agregado
- Autenticacion: login en dos pasos, Argon2id (con re-hash transparente), JWT de acceso de 15 min y refresco opaco
  de 7 dias con rotacion, deteccion de reutilizacion (revoca la cadena) y logout.
- Bloqueo tras 5 intentos fallidos (login y MFA) con desbloqueo automatico a los 15 min y manual por `admin`.
- MFA TOTP (RFC 6238, verificado con los vectores del RFC), obligatorio para `admin`; secreto cifrado AES-256-GCM
  ligado al usuario; anti-repeticion de codigos; 10 codigos de recuperacion de un solo uso (solo se guarda su HMAC).
- RBAC por dependencia (`requiere_rol`); el rol vigente y el estado `activo` se leen de la BD en cada solicitud.
- Endpoints: `/auth/{login,refresh,logout,yo,cambiar-clave,mfa/enrolar,mfa/activar,mfa/verificar}` y
  `/usuarios` (crear, listar por cursor, activar/desactivar, desbloquear, reiniciar MFA).
- Politica de claves NIST 800-63B (>= 12 caracteres, sin reglas de composicion, lista de prohibidas ampliable).
- Servicio de auditoria (`registrar`) con correlacion e IP; los intentos fuera de rol quedan auditados. Sin datos personales.
- Migracion `0002`: `token_refresco`, `codigo_recuperacion_mfa`, `usuario.mfa_ultimo_paso`.
- CLI `python -m api_core.identidad.cli crear-admin` (idempotente; credenciales por entorno).
- Pruebas: 92 en total (69 nuevas), cobertura 96 %.
### Cambiado
- Nuevas variables obligatorias: `TAWA_JWT_SECRETO`, `TAWA_CLAVE_CIFRADO` (la API no arranca sin ellas).
- Nuevas dependencias: argon2-cffi, PyJWT, cryptography, email-validator. `coverage` sigue greenlets.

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
