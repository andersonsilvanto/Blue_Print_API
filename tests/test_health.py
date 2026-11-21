import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok_with_valid_bearer_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GATEWAY_API_KEY", "test-gateway-key")

    response = client.get(
        "/health", headers={"Authorization": "Bearer test-gateway-key"}
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_rejects_missing_bearer_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GATEWAY_API_KEY", "test-gateway-key")

    response = client.get("/health")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_health_rejects_invalid_bearer_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GATEWAY_API_KEY", "test-gateway-key")

    response = client.get(
        "/health", headers={"Authorization": "Bearer invalid-key"}
    )

    assert response.status_code == 401
    assert "test-gateway-key" not in response.text
