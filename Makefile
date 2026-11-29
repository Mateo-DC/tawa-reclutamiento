.PHONY: instalar pruebas lint tipos auditar levantar bajar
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
levantar:
	docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --build
bajar:
	docker compose -f infra/docker-compose.yml --env-file infra/.env down
