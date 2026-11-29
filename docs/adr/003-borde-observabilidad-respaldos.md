# ADR-003: Borde TLS, observabilidad y respaldos
Estado: propuesta (ratificar en G1) · Trazabilidad: RNF-02, RNF-03, RNF-04, RNF-05, PA-04, PA-08

1. **Nginx por plantillas (`envsubst`)**: HSTS, puertos y nombre de servidor por entorno sin editar archivos; `NGINX_ENVSUBST_FILTER=^NGINX_`
   evita que se sustituyan variables propias de Nginx. HSTS vale 0 en desarrollo (no fija el navegador a un certificado autofirmado).
2. **TLS 1.2/1.3** con suites AEAD; sin tickets de sesion. Certificado de produccion (corporativo o Let's Encrypt): supuesto 8, pendiente.
3. **Limites**: `/api/v1/auth/` 30 req/min por IP (rafaga 10); API general 20 req/s (rafaga 40); 429 con el formato `{codigo,mensaje,detalle}`.
   Limite por IP: detras de NAT corporativo varios usuarios comparten IP; revisar con datos reales. Complementa (no sustituye) el bloqueo por cuenta (ADR-002).
4. **`X-Forwarded-For` se sobrescribe** en Nginx (no se acumula) y `api-core` solo lo acepta desde redes de confianza.
5. **CSP estricta** en todo salvo Swagger/ReDoc, que requieren jsDelivr. Decision: mantener la documentacion interactiva disponible.
   Alternativa si el patrocinador la prefiere: servirla autoalojada o desactivarla en produccion.
6. **Metricas**: ademas de HTTP, `bd_disponible` y `bd_tamano_bytes` (consulta en cada scrape, timeout 2 s) en lugar de desplegar un exporter adicional.
   Faltan metricas de Celery/colas (Etapa 3).
7. **Alertas** como reglas de Prometheus con pruebas unitarias; sin Alertmanager ni canal de notificacion todavia (pendiente).
8. **pgBackRest en la imagen de Postgres** + contenedor `backup` con el mismo binario: respaldo local sobre el directorio de datos compartido,
   WAL por `archive_command`, full semanal + diferencial diario, cifrado AES-256 y configuracion solo por entorno. Repositorio externo: pendiente (supuesto 9).
9. **Restauracion probada en aislamiento** con guardas, `pg_amcheck`, comparacion con el origen y verificacion del trigger de auditoria.
