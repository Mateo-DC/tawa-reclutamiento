# Respaldos y restauracion (pgBackRest) — RNF-05

## Como funciona
- **Imagen** `infra/postgres/Dockerfile`: PostgreSQL 17 + pgBackRest. `postgres` archiva cada WAL en el repositorio
  (`archive_command`); `archive_timeout=300` fuerza un WAL cada 5 min con actividad => **RPO de minutos** (meta: <= 24 h).
- **Servicio `backup`** (`infra/backup/programador.sh`): crea la *stanza*, verifica el archivado, hace un **full inicial** y luego
  **full semanal (domingo) + diferencial diario a las 02:00** (hora de Lima, `RESPALDO_HORA`). Tres reintentos separados 15 min.
  Retencion: 4 full y 7 diferenciales. Healthcheck: falla si no hay un respaldo correcto de menos de 26 h.
- **Cifrado** AES-256 del repositorio (`PGBACKREST_CLAVE_CIFRADO`). Verificado: ningun archivo del repositorio contiene texto plano de datos.
- Toda la configuracion va por variables `PGBACKREST_*` (sin archivos con secretos).

## ⚠ Limitaciones y decisiones pendientes (leer antes de produccion)
1. **El repositorio por defecto es un volumen Docker en el MISMO servidor.** Protege contra errores logicos y corrupcion, **no contra la
   perdida del servidor o del disco**. Para cumplir RNF-05 en produccion hay que apuntar el repositorio a almacenamiento externo
   (supuesto 9, pendiente): p. ej. S3 compatible (`PGBACKREST_REPO1_TYPE=s3`, `..._S3_BUCKET`, `..._S3_ENDPOINT`, `..._S3_KEY`, `..._S3_KEY_SECRET`,
   `..._S3_REGION`) o SFTP. El resto de la configuracion no cambia.
2. **Custodia de la clave de cifrado:** si se pierde `PGBACKREST_CLAVE_CIFRADO`, los respaldos son irrecuperables. Guardarla ademas fuera del
   servidor (gestor de secretos / sobre sellado) y definir responsable.
3. **No hay alerta por respaldo fallido todavia** (solo el healthcheck del contenedor). Pendiente: canal de notificacion con el patrocinador.
4. El respaldo local monta el directorio de datos en lectura/escritura en el contenedor `backup` (configuracion habitual de pgBackRest en Docker).
5. Cambiar de `postgres:17-alpine` (bloque 1) a la imagen Debian cambia la libreria de collation (musl -> glibc): **recrear los volumenes**
   (`docker compose down -v`) si ya se habian creado en desarrollo. No aplica a produccion (aun no existe).
6. Aun no se probo con Docker ni con PostgreSQL 17 (ver `docs/g1-checklist.md`).

## Prueba de restauracion (evidencia para G1; luego trimestral y antes de G5)
```bash
make restauracion          # = docker compose exec -u postgres backup bash /scripts/probar-restauracion.sh
```
Restaura el ultimo respaldo + WAL en un directorio **aislado** (nunca sobre el cluster en uso; el script se niega si `RESTORE_DIR` es el
cluster activo o un directorio ajeno), arranca una instancia temporal sin red, ejecuta `pg_amcheck`, compara el conteo de cada tabla con
el origen, comprueba que la auditoria sigue rechazando UPDATE/DELETE y mide el RTO (umbral 4 h). Sale con codigo != 0 si algo falla y
emite una linea JSON de resultado. Guardar la salida en `docs/evidencias/`.

Resultado en el entorno de desarrollo (BD pequena): `docs/evidencias/g1/restauracion.txt` — RTO de segundos. **El RTO real crece con el tamano
de la BD y la velocidad del repositorio**: medirlo con volumen representativo (5 000 candidatos + CVs) antes de G5.

## Recuperacion real (desastre)
1. Detener `api-core` y `postgres`; conservar el volumen danado.
2. Contenedor temporal con el volumen `pgdata` vacio: `pgbackrest --stanza=tawa restore` (ultimo estado) o
   `--type=time "--target=2026-12-01 09:30:00-05"` (punto en el tiempo, p. ej. justo antes de un borrado accidental).
3. Levantar `postgres`, validar con `probar-restauracion.sh` (o conteos), y recien entonces `api-core`.
4. Registrar el incidente; si hubo datos personales comprometidos, notificar a la ANPD en 48 h (RNF-04).
