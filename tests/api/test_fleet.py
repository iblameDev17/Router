"""API tests for GET /drivers and GET /trucks."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_drivers_and_trucks_filters(api_client: TestClient) -> None:
    drivers = api_client.get("/drivers", params={"depot": "DEL", "available_only": "true"})
    assert drivers.status_code == 200
    assert {d["driver_id"] for d in drivers.json()} == {"D021", "D012"}

    trucks = api_client.get("/trucks", params={"depot": "DEL", "available_only": "true"})
    assert trucks.status_code == 200
    assert [t["truck_id"] for t in trucks.json()] == ["T006"]


def test_fleet_rejects_invalid_depot_query(api_client: TestClient) -> None:
    resp = api_client.get("/drivers", params={"depot": "XYZ"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
