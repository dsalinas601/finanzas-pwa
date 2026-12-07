FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=America/Bogota \
    DATABASE_PATH=/app/data/finanzas.db

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src

# Instalación editable desde pyproject.toml para conservar scripts SQL y estáticos en /app/src
RUN pip install --no-cache-dir --editable . \
    && mkdir -p /app/data/backups

EXPOSE 8000

VOLUME ["/app/data"]

CMD ["uvicorn", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--log-level", "info", "--no-proxy-headers", "finanzas_pwa.main:app"]
