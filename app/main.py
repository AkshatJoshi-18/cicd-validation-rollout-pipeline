"""Containerized demo REST API for CI/CD validation and automated rollout verification."""

from __future__ import annotations

import os
import platform
import socket
from datetime import datetime, timezone
from typing import Any

from flask import Flask, jsonify

TRUE_VALUES = {"1", "true", "yes", "on"}


def _is_truthy(value: str | None) -> bool:
    """Return True when an environment variable represents an enabled boolean flag."""
    if value is None:
        return False
    return value.strip().lower() in TRUE_VALUES


def create_app() -> Flask:
    """Application factory for the CI/CD validation demo service."""
    app = Flask(__name__)

    @app.get("/")
    def index() -> tuple[Any, int]:
        """Return service overview and available API endpoints."""
        return (
            jsonify(
                {
                    "service": os.getenv("APP_NAME", "cicd-validation-rollout-api"),
                    "version": os.getenv("APP_VERSION", "1.0.0"),
                    "environment": os.getenv("APP_ENV", "local"),
                    "endpoints": {
                        "health": "/api/v1/health",
                        "info": "/api/v1/info",
                    },
                }
            ),
            200,
        )

    @app.get("/api/v1/health")
    def health() -> tuple[Any, int]:
        """Return service health status; honors SIMULATE_FAILURE=true for rollback testing."""
        simulate_failure = _is_truthy(os.getenv("SIMULATE_FAILURE", "false"))
        payload = {
            "service": os.getenv("APP_NAME", "cicd-validation-rollout-api"),
            "version": os.getenv("APP_VERSION", "1.0.0"),
            "environment": os.getenv("APP_ENV", "local"),
            "status": "unhealthy" if simulate_failure else "healthy",
            "simulated_failure": simulate_failure,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        status_code = 503 if simulate_failure else 200
        return jsonify(payload), status_code

    @app.get("/api/v1/info")
    def info() -> tuple[Any, int]:
        """Return build metadata, commit SHA, and runtime host details."""
        payload = {
            "app_name": os.getenv("APP_NAME", "cicd-validation-rollout-api"),
            "version": os.getenv("APP_VERSION", "1.0.0"),
            "environment": os.getenv("APP_ENV", "local"),
            "commit_sha": os.getenv("COMMIT_SHA", "local-dev"),
            "build_number": os.getenv("BUILD_NUMBER", "0"),
            "build_timestamp": os.getenv("BUILD_TIMESTAMP", "unknown"),
            "host": {
                "hostname": socket.gethostname(),
                "platform": platform.platform(),
                "python_version": platform.python_version(),
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        return jsonify(payload), 200

    @app.errorhandler(404)
    def not_found(_error: Exception) -> tuple[Any, int]:
        """Return structured JSON for unknown routes."""
        return jsonify({"error": "Not Found", "status": 404}), 404

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    host = os.getenv("HOST", "0.0.0.0")
    app.run(host=host, port=port)
