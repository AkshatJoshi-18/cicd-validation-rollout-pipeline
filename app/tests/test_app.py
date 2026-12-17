"""Unit tests for the containerized Flask REST API."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Allow running pytest from repository root or app/ directory
APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from main import create_app  # noqa: E402


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    """Create a Flask test client with deterministic test environment defaults."""
    monkeypatch.setenv("APP_NAME", "cicd-validation-rollout-api")
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("COMMIT_SHA", "abc1234")
    monkeypatch.setenv("BUILD_NUMBER", "42")
    monkeypatch.setenv("BUILD_TIMESTAMP", "2026-12-17T00:00:00Z")
    monkeypatch.setenv("SIMULATE_FAILURE", "false")

    app = create_app()
    app.config.update({"TESTING": True})
    with app.test_client() as test_client:
        yield test_client


def test_index_endpoint(client) -> None:
    """Root endpoint should return service metadata and endpoint links."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.get_json()
    assert data["service"] == "cicd-validation-rollout-api"
    assert data["version"] == "1.2.3"
    assert data["environment"] == "test"
    assert data["endpoints"]["health"] == "/api/v1/health"
    assert data["endpoints"]["info"] == "/api/v1/info"


def test_health_endpoint_healthy(client) -> None:
    """Health endpoint should return HTTP 200 and healthy status by default."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "healthy"
    assert data["simulated_failure"] is False
    assert data["version"] == "1.2.3"
    assert data["environment"] == "test"
    assert "timestamp" in data


@pytest.mark.parametrize("flag", ["true", "TRUE", "1", "yes"])
def test_health_endpoint_simulated_failure(client, monkeypatch: pytest.MonkeyPatch, flag: str) -> None:
    """Health endpoint should return HTTP 503 when SIMULATE_FAILURE is enabled."""
    monkeypatch.setenv("SIMULATE_FAILURE", flag)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    data = response.get_json()
    assert data["status"] == "unhealthy"
    assert data["simulated_failure"] is True
    assert data["version"] == "1.2.3"


def test_health_endpoint_recovers_after_failure_cleared(client, monkeypatch: pytest.MonkeyPatch) -> None:
    """Health endpoint should recover to HTTP 200 when SIMULATE_FAILURE is disabled."""
    monkeypatch.setenv("SIMULATE_FAILURE", "true")
    assert client.get("/api/v1/health").status_code == 503

    monkeypatch.setenv("SIMULATE_FAILURE", "false")
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "healthy"


def test_info_endpoint_returns_build_and_host_metadata(client) -> None:
    """Info endpoint should return build metadata, commit SHA, and host info."""
    response = client.get("/api/v1/info")
    assert response.status_code == 200
    data = response.get_json()
    assert data["app_name"] == "cicd-validation-rollout-api"
    assert data["version"] == "1.2.3"
    assert data["environment"] == "test"
    assert data["commit_sha"] == "abc1234"
    assert data["build_number"] == "42"
    assert data["build_timestamp"] == "2026-12-17T00:00:00Z"
    assert "hostname" in data["host"]
    assert "platform" in data["host"]
    assert "python_version" in data["host"]


def test_not_found_returns_json_404(client) -> None:
    """Unknown routes should return structured JSON 404 errors."""
    response = client.get("/api/v1/nonexistent")
    assert response.status_code == 404
    data = response.get_json()
    assert data["error"] == "Not Found"
    assert data["status"] == 404
