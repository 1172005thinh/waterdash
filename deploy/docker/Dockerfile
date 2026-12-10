# Multi-target Dockerfile for waterdash (A1 / B6 aligned)
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY ml/requirements.txt ml/requirements.txt
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

FROM base AS test
COPY backend/requirements-dev.txt backend/requirements-dev.txt
RUN pip install --no-cache-dir -r backend/requirements-dev.txt

FROM base AS api
RUN useradd --create-home --shell /bin/sh waterdash
COPY backend/ backend/
COPY ml/ ml/
RUN mkdir -p /data && chown -R waterdash:waterdash /app /data
USER waterdash
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')" || exit 1
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS ml
COPY backend/ backend/
COPY ml/ ml/
COPY deploy/docker/sagemaker-entrypoint.sh /usr/local/bin/sagemaker-entrypoint.sh
RUN chmod +x /usr/local/bin/sagemaker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/sagemaker-entrypoint.sh"]
