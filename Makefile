.PHONY: instalar pruebas lint tipos auditar contrato certs levantar bajar verificar-infra restauracion
instalar:
	cd backend && pip install -r requirements.txt -r requirements-dev.txt
pruebas:
	cd backend && python -m pytest --cov --cov-fail-under=80
lint:
	cd backend && ruff check . && ruff format --check .
tipos:
	cd backend && mypy api_core
auditar:
	cd backend && pip-audit -r requirements.txt
contrato:  ## regenera docs/contratos/openapi.json (revisar el diff: un cambio incompatible exige version mayor)
	python scripts/exportar_openapi.py
certs:  ## certificado AUTOFIRMADO de desarrollo
	infra/nginx/generar-certs-dev.sh
levantar: certs
	docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --build
bajar:
	docker compose -f infra/docker-compose.yml --env-file infra/.env down
verificar-infra:  ## requiere nginx, promtool, shellcheck locales
	find infra -name '*.sh' -print0 | xargs -0 shellcheck -S warning
	promtool check rules infra/prometheus/alertas.yml && promtool test rules infra/prometheus/alertas_test.yml
	sudo infra/nginx/probar-nginx.sh
restauracion:  ## prueba de restauracion aislada (evidencia G1)
	docker compose -f infra/docker-compose.yml --env-file infra/.env exec -u postgres backup bash /scripts/probar-restauracion.sh
