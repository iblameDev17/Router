"""API tests for assignment lifecycle endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from order_routing.constants import DEPOTS


def _route_bom_order(client: TestClient, order_id: str = "O100") -> None:
    bom_lat, bom_lon = DEPOTS["BOM"]
    resp = client.post(
        "/orders/route",
        json={
            "order_id": order_id,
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
        },
    )
    assert resp.status_code == 201


def test_assignment_lifecycle_endpoints(api_client: TestClient) -> None:
    assert api_client.get("/assignments/MISSING").status_code == 404

    _route_bom_order(api_client, "O100")
    listed = api_client.get("/assignments", params={"status": "ACTIVE"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    fetched = api_client.get("/assignments/O100")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "ACTIVE"

    cancelled = api_client.delete("/assignments/O100")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert api_client.delete("/assignments/O100").status_code == 200  # idempotent

    assert api_client.post("/assignments/O100/complete").status_code == 409

    # Re-route after cancel and complete
    _route_bom_order(api_client, "O100")
    completed = api_client.post("/assignments/O100/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"
    assert api_client.post("/assignments/O100/complete").status_code == 200  # idempotent
    assert api_client.delete("/assignments/O100").status_code == 409
