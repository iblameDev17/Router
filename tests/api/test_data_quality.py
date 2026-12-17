"""API tests for GET /data-quality."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_data_quality_endpoint(api_client: TestClient) -> None:
    resp = api_client.get("/data-quality")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] > 0
    codes = {item["code"] for item in body["findings"]}
    assert "TRUCK_IN_MAINTENANCE" in codes
    assert "DRIVER_OFF_DUTY" in codes
    assert "DEPOT_NO_HAZMAT_DRIVER" in codes
