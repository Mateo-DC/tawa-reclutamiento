# Evidencias de la puerta G1
Salidas reales de las verificaciones, generadas en el entorno de desarrollo del asistente (Linux, PostgreSQL 16, nginx 1.24, pgBackRest 2.50,
Prometheus 2.45, **sin Docker**). Sirven como evidencia preliminar y como referencia del formato esperado; **deben repetirse en el entorno Docker del
equipo** y reemplazarse por sus salidas antes de aprobar G1.

| Archivo | Se regenera con |
|---|---|
| `nginx.txt` | `infra/nginx/probar-nginx.sh` |
| `prometheus-reglas.txt` | `promtool check rules` / `promtool test rules` sobre `infra/prometheus/` |
| `prometheus-dashboard.txt` | `infra/prometheus/validar_dashboard.py http://localhost:9090 --exigir-datos` (con trafico) |
| `restauracion.txt`, `restauracion-guardas.txt` | `make restauracion` |
