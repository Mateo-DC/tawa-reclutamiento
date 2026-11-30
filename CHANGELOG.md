# Changelog
Formato: [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) · Versionado semantico.

## [Sin liberar] - Datos de demostración y seguimiento de postulaciones

- Comando Compose `sembrar-demo` para desarrollo. Crea cinco cuentas con claves iniciales configurables o aleatorias, dos empresas, cuatro vacantes y tres postulaciones. La operación es atómica y conserva los registros existentes al repetirse.
- Seguimiento de postulaciones desde el detalle de la vacante. La API valida la transición y el estado leído, aplica los permisos y registra el cambio en la auditoría.
- Contrato OpenAPI actualizado y pruebas de aislamiento, repetición de la carga, reversión y cambios de etapa.

## [Sin liberar] - Etapa 2, frontend (E6-E8) y demostración SOA

### Agregado
- SPA Angular 22.3 y Material. Inicio de sesión, enrolamiento y verificación TOTP, códigos de recuperación, guards por rol y refresco concurrente con una sola rotación.
- Pantallas de clientes, alta de usuarios y vacantes. Publicación en el portal en tres acciones, edición con control de versión, retiro y cierre con motivo.
- Importación CSV/XLSX desde el detalle de la vacante, con plantilla descargable, validación previa, informe por fila y listado con DNI enmascarado.
- Catálogo paginado de reclutadores activos para administradores. Contrato OpenAPI de la API con versión 1.0.0.
- Flujo REST → SOAP para simular la difusión de una vacante. El adaptador se ejecuta como servicio independiente y devuelve una referencia repetible por versión de vacante.
- Pruebas de sesión y permisos en Angular, pruebas de integración del catálogo y SOAP, y guía de demostración.

### Cambiado
- Nginx compila y sirve la SPA desde su imagen. El job de frontend ejecuta instalación reproducible, auditoría, lint, pruebas y build en cada PR.

## [Sin liberar] - Etapa 2, backend (E1-E5): clientes, vacantes e importacion
### Agregado
- **SV-01:** `/clientes` y `/vacantes` (CRUD, estados `borrador -> publicada -> en_proceso -> cerrada`, publicar/retirar/cerrar, asignacion de reclutador solo admin,
  concurrencia optimista con `version`, paginacion por cursor, busqueda con comodines escapados). Visibilidad por rol (404 para lo no visible).
- **Importacion** `POST /postulaciones/importar` (CSV/XLSX, simulacion, informe por fila sin datos personales), `GET /postulaciones`, `GET /candidatos/{id}/dni`
  (auditado), `/portales` (catalogo; admin gestiona), `GET /postulaciones/plantilla`.
- **Datos personales:** `candidato` con DNI y correo cifrados (AES-256-GCM) e indice ciego (HMAC, `TAWA_CLAVE_INDICE`); `payload_origen` solo con columnas no personales.
- **Lectura segura de archivos:** limites (5 MB, 5 000 filas), contenido real vs extension, zip-bomb, macros, formulas no evaluadas, defusedxml.
- Migracion `0003`: `cliente`, `vacante`, `portal_origen` (sembrado: Bumeran, Computrabajo, Carga manual), `candidato` (indice trigram), `postulacion`; FK real `usuario.id_cliente`.
- Contrato `docs/contratos/openapi.json` regenerado (26 rutas); ADR-004; `docs/importacion-postulaciones.md`.
- Pruebas: 250 en total (141 nuevas), cobertura 97 %.
### Cambiado
- **Un usuario `cliente` exige una empresa** (`id_cliente` obligatorio y existente; CHECK en BD). `POST /usuarios` valida el cliente.
- Nueva variable obligatoria `TAWA_CLAVE_INDICE` (distinta de `TAWA_CLAVE_CIFRADO`).
- La auditoria guarda SQL `NULL` (no JSON `null`) cuando no hay detalle.
- Dependencias nuevas: python-multipart, openpyxl (+et_xmlfile), defusedxml (ahora tambien en ejecucion).

## [Sin liberar] - Etapa 1, bloque 3 (T8-T12): borde, observabilidad, respaldos, CI y puerta G1
### Agregado
- **Nginx (T8):** plantillas `envsubst`; TLS 1.2/1.3, HSTS configurable, CSP, redireccion HTTP->HTTPS, `limit_req` en `/auth` (30/min) y en la API,
  429 en formato uniforme, `X-Forwarded-For` sobrescrito, correlacion validada. `generar-certs-dev.sh` y `probar-nginx.sh` (21 comprobaciones reales).
- **Observabilidad (T9):** metricas `bd_disponible` y `bd_tamano_bytes`; 7 reglas Prometheus (3 de grabacion, 4 alertas) con pruebas unitarias;
  dashboard de Grafana provisionado y `validar_dashboard.py` (ejecuta cada consulta contra Prometheus).
- **CI (T10):** workflow de 4 jobs (backend, infra, imagenes, frontend), Dependabot, plantilla de PR con la DoD. Contrato `docs/contratos/openapi.json`
  versionado y verificado; prueba estructural "todo endpoint nuevo exige autenticacion".
- **Respaldos (T11):** imagen Postgres 17 + pgBackRest, archivado continuo de WAL, servicio `backup` (full semanal + diff diario 02:00, full inicial,
  reintentos, parada limpia), repositorio cifrado AES-256, `probar-restauracion.sh` con guardas (restauracion aislada, `pg_amcheck`, comparacion con el origen,
  auditoria inmutable, RTO).
- **G1 (T12):** `docs/g1-checklist.md`, `docs/evidencias/g1/`, `docs/arquitectura/linea-base-v1.0.md` (propuesta), ADR-003, `docs/operacion-respaldos.md`, `docs/ci.md`.
- Pruebas: 109 en total (17 nuevas), cobertura 96 %.
### Cambiado
- `postgres` pasa de `postgres:17-alpine` a una imagen Debian con pgBackRest: **recrear volumenes de desarrollo** (`docker compose down -v`).
- Nuevas variables: `PGBACKREST_CLAVE_CIFRADO` (obligatoria), `NGINX_PUERTO_HTTPS`, `NGINX_SERVER_NAME`, `NGINX_HSTS_MAX_AGE`, `RESPALDO_HORA`, `TZ`.
- Puertos publicados: 8080 (redireccion) y 8443 (HTTPS). `/metrics` ahora consulta la BD en cada scrape.
- Dependencia de desarrollo: `openapi-spec-validator`.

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
