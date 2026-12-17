# Multi-stage Dockerfile with lean non-root runtime and built-in HEALTHCHECK
# hadolint ignore=DL3007
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


FROM python:3.12-slim AS runtime

ARG APP_NAME="cicd-validation-rollout-api"
ARG APP_VERSION="1.0.0"
ARG APP_ENV="production"
ARG COMMIT_SHA="unknown"
ARG BUILD_NUMBER="0"
ARG BUILD_TIMESTAMP="unknown"

LABEL org.opencontainers.image.title="${APP_NAME}" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${COMMIT_SHA}" \
      org.opencontainers.image.created="${BUILD_TIMESTAMP}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_NAME="${APP_NAME}" \
    APP_VERSION="${APP_VERSION}" \
    APP_ENV="${APP_ENV}" \
    COMMIT_SHA="${COMMIT_SHA}" \
    BUILD_NUMBER="${BUILD_NUMBER}" \
    BUILD_TIMESTAMP="${BUILD_TIMESTAMP}" \
    SIMULATE_FAILURE="false" \
    PORT="8080"

WORKDIR /app

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /sbin/nologin --create-home appuser

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appgroup main.py ./main.py

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, sys, urllib.request; port = os.getenv('PORT', '8080'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health', timeout=3).status == 200 else 1)"]

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--threads", "4", "--timeout", "30", "main:app"]
