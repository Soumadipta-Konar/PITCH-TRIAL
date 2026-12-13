# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY backend/pyproject.toml /app/backend/pyproject.toml
COPY backend/pitchtrial /app/backend/pitchtrial
COPY config /app/config
COPY data/curated /app/data/curated
COPY backend/tests/fixtures/repos /app/backend/tests/fixtures/repos

RUN pip install --upgrade pip && pip install /app/backend

RUN mkdir -p /app/data/runtime /app/logs

EXPOSE 8000

CMD ["sh", "-c", "uvicorn pitchtrial.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
