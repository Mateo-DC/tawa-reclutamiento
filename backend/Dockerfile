FROM python:3.15-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY alembic.ini .
COPY api_core ./api_core
COPY migraciones ./migraciones
RUN useradd --system --uid 10001 --no-create-home tawa
USER 10001
EXPOSE 8000
ENV WEB_CONCURRENCY=2
CMD ["sh", "-c", "exec gunicorn api_core.main:app -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000 -w ${WEB_CONCURRENCY} --timeout 30 --graceful-timeout 20"]
