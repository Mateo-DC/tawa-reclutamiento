# ADR-002: Identidad, sesiones y MFA (SV-07)
Estado: propuesta (ratificar en G1) · Trazabilidad: RNF-03, RNF-04, PA-04

1. **Login en dos pasos** con tokens temporales tipados (`preauth_mfa`, `preauth_enrolar`, 5 min). Un token temporal nunca
   sirve como acceso y viceversa (claim `tipo` verificado).
2. **JWT HS256** de 15 min; **refresco opaco** (256 bits, solo SHA-256 en BD), 7 dias, rotacion estricta por familia.
   Reutilizacion => revocacion de toda la cadena. Las operaciones sobre una familia se serializan con un bloqueo consultivo
   de PostgreSQL. Consecuencia: dos refrescos simultaneos legitimos con el mismo token cierran la sesion (comportamiento deseado).
3. **El rol y `activo` se leen de la BD en cada solicitud**: desactivar o cambiar de rol surte efecto inmediato; el coste es
   una consulta por PK por solicitud.
4. **Bloqueo**: 5 fallos (contrasena o MFA) => 15 min; contador incrementado de forma atomica; el exito lo reinicia.
   Trade-offs conocidos: (a) un atacante que conoce la clave del admin puede bloquearlo repitiendo codigos MFA erroneos (DoS
   temporal); (b) la respuesta 423 revela que la cuenta existe. Se acepta (a) frente a permitir fuerza bruta de TOTP; (b) se
   acepta por usabilidad. Mitigacion pendiente: limite por IP en Nginx (`limit_req`, T8).
5. **TOTP propio** (RFC 6238, ~40 lineas, vectores del RFC en las pruebas) en lugar de una libreria: menos dependencias.
   Ventana +-1 paso; `mfa_ultimo_paso` impide reutilizar un codigo.
6. **Cifrado del secreto MFA**: AES-256-GCM con AAD = id del usuario. Clave unica por entorno (sin versionado todavia).
   Pendiente: identificador de version de clave para rotacion sin perdida.
7. **Codigos de recuperacion**: 80 bits, solo HMAC-SHA256 (clave derivada) => comparacion rapida y segura.
8. **Politica de claves** NIST: >= 12, <= 128, sin composicion forzada. La lista de prohibidas incluida es pequena a
   proposito (sin consultas externas); se amplia con `TAWA_CLAVES_PROHIBIDAS_ARCHIVO`.
9. **IP de origen**: `X-Forwarded-For` solo si el par TCP pertenece a `TAWA_PROXIES_CONFIABLES`.
10. **Alcance MFA**: obligatorio para admin; el modelo y el login ya lo exigen a cualquier usuario con `mfa_activo`, pero aun
    no hay enrolamiento para otros roles (requeriria un endpoint autenticado; se anade cuando el negocio lo pida).
