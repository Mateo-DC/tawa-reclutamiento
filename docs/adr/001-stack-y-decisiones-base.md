# ADR-001: Decisiones base de la Etapa 1
Estado: propuesta (pendiente de ratificar en G1) · Trazabilidad: PA-04, PA-06, PA-08, RNF-03, RNF-04

1. **Un contenedor `api-core` modular** (no uno por servicio): modulos con limites claros, extraibles despues (seccion 6.1).
2. **UUID** como clave primaria de `usuario`/`reclutador` (no enumerables). `auditoria` usa `bigint identity` (orden total).
3. **Dos roles de BD**: `tawa_migrador` (DDL) y `tawa_app` (DML minimo). `auditoria`: solo INSERT/SELECT + trigger
   contra UPDATE/DELETE/TRUNCATE. Un superusuario de BD aun puede alterar la tabla: mitigacion futura = replicar
   auditoria a almacenamiento externo.
4. **Tarea `migrar`** de un solo uso en Compose (no se ejecutan migraciones al arrancar la API): evita carreras y
   permite que la API nunca tenga credenciales de DDL.
5. **`/metrics` no se expone por Nginx**; Prometheus lo consulta por la red interna.
6. **Red `interna` sin salida a internet**; solo nginx/prometheus/grafana tocan la red `publica` para publicar puertos
   (los dos ultimos solo en 127.0.0.1).
7. **Claves de BD/Redis alfanumericas** (se incrustan en URLs). Generar con `openssl rand -hex 24`.
8. **`id_cliente` sin FK** en `usuario` hasta crear `cliente` (Etapa 2).
9. **Dependencias fijadas** con `pip freeze` (`requirements.txt`) y auditadas con `pip-audit`.
