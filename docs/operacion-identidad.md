# Operacion de identidad (SV-07)

## Alta del primer administrador
Ver README. El comando es idempotente. Luego el admin crea al resto de usuarios con `POST /api/v1/usuarios`.

## Flujo de login
1. `POST /auth/login` -> `autenticado` (reclutador/cliente sin MFA), `mfa_requerido` o `mfa_enrolamiento_requerido`.
2. Admin sin MFA: `POST /auth/mfa/enrolar` (secreto + `uri_otpauth` para el QR) y `POST /auth/mfa/activar` con el primer
   codigo -> tokens + 10 codigos de recuperacion (se muestran una sola vez).
3. Admin con MFA: `POST /auth/mfa/verificar` con TOTP o un codigo de recuperacion.
4. `POST /auth/refresh` rota el refresco; reutilizar uno ya usado revoca toda la cadena (el cliente debe volver a iniciar sesion).

## Emergencias
- **Cuenta bloqueada:** se libera sola a los 15 min o con `POST /usuarios/{id}/desbloquear` (admin).
- **Admin pierde dispositivo y codigos:** otro admin ejecuta `POST /usuarios/{id}/mfa/reiniciar`; el afectado vuelve a enrolar.
  Si era el UNICO admin: ejecutar como propietario de la BD
  `UPDATE usuario SET mfa_activo=false, secreto_mfa=NULL, mfa_ultimo_paso=NULL WHERE correo='...'; DELETE FROM codigo_recuperacion_mfa WHERE id_usuario=(...);`
  y registrar el hecho manualmente (la auditoria no se puede editar, pero si anexar un evento).
- **Sospecha de robo de sesion:** `PATCH /usuarios/{id}` con `activo=false` (revoca refrescos y bloquea el acceso al instante).

## Rotacion de secretos
- `TAWA_JWT_SECRETO`: al cambiarlo se invalidan los tokens de acceso vigentes (maximo 15 min de impacto) y los de preautenticacion.
- `TAWA_CLAVE_CIFRADO`: cifra los secretos MFA y deriva el HMAC de los codigos de recuperacion. Cambiarla SIN migrar los datos
  invalida el MFA de todos los usuarios; hay que reiniciarlo para cada uno. (Re-cifrado con doble clave: pendiente, ver ADR-002.)

## Clave del indice ciego (`TAWA_CLAVE_INDICE`, Etapa 2)
- Protege la unicidad y la busqueda exacta de **DNI y correo de candidatos** (HMAC-SHA256). Es **distinta** de `TAWA_CLAVE_CIFRADO` y debe custodiarse
  por separado: un DNI tiene solo 8 digitos, asi que con la BD **y** esta clave los DNI serian recuperables por fuerza bruta.
- Perderla = no poder detectar candidatos existentes (cada importacion los crearia de nuevo). Rotarla exige descifrar cada DNI/correo y recalcular
  `dni_indice`/`correo_indice` en una migracion de datos (no implementada todavia; backlog junto con el versionado de `TAWA_CLAVE_CIFRADO`).
