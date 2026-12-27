# Federated Smart Blood Bank — Backend Production Image
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root application user
RUN useradd --create-home --shell /bin/bash appuser

COPY requirements.txt /app/
# Include PyTorch CPU wheel index so pinned torch==*+cpu resolves reliably
RUN pip install --upgrade pip \
    && pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

COPY --chown=appuser:appuser docker/entrypoint.sh /app/entrypoint.sh
RUN sed -i 's/\r$//' /app/entrypoint.sh && chmod +x /app/entrypoint.sh

COPY --chown=appuser:appuser backend /app/backend
COPY --chown=appuser:appuser ml /app/ml
COPY --chown=appuser:appuser federated /app/federated

WORKDIR /app/backend
RUN mkdir -p /app/backend/staticfiles /app/backend/media /var/log/smartbloodbank \
    && chown -R appuser:appuser /app/backend/staticfiles /app/backend/media /var/log/smartbloodbank

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/v1/health/ || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--worker-tmp-dir", "/dev/shm", "--timeout", "120", "--graceful-timeout", "30", "--max-requests", "1000", "--max-requests-jitter", "100", "--access-logfile", "-", "--error-logfile", "-"]
