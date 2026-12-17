"""API tests for idempotency replay and conflict."""

from __future__ import annotations

from fastapi.testclient import TestClient

from order_routing.constants import DEPOTS


def test_route_idempotency_replay_and_conflict(api_client: TestClient) -> None:
    bom_lat, bom_lon = DEPOTS["BOM"]
    payload = {
        "order_id": "O_IDEM",
        "customer": "Cust",
        "pickup_lat": bom_lat,
        "pickup_lon": bom_lon,
        "drop_lat": bom_lat + 0.05,
        "drop_lon": bom_lon + 0.05,
        "weight_kg": 500.0,
        "volume_m3": 2.0,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard",
    }
    first = api_client.post("/orders/route", json=payload)
    assert first.status_code == 201
    assert first.json()["replayed"] is False

    replay = api_client.post("/orders/route", json=payload)
    assert replay.status_code == 200
    assert replay.json()["replayed"] is True

    conflict = api_client.post("/orders/route", json={**payload, "weight_kg": 600.0})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
