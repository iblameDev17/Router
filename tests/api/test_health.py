"""API tests for GET /health and X-Request-ID header."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_returns_counts_and_request_id(api_client: TestClient) -> None:
    resp = api_client.get("/health", headers={"X-Request-ID": "req-health-1"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-health-1"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["trucks"] == 5
    assert body["drivers"] == 5
    assert body["active_assignments"] == 0


def test_health_503_when_db_unavailable(api_client: TestClient, monkeypatch) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr("order_routing.services.fleet_service.FleetService.health", boom)
    resp = api_client.get("/health")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "HEALTH_CHECK_FAILED"
