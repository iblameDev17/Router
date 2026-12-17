"""API tests for POST /orders/route."""

from __future__ import annotations

from fastapi.testclient import TestClient

from order_routing.constants import DEPOTS


def test_route_order_success_and_unroutable(api_client: TestClient) -> None:
    bom_lat, bom_lon = DEPOTS["BOM"]
    resp = api_client.post(
        "/orders/route",
        json={
            "order_id": "O0002",
            "customer": "Customer A",
            "pickup_lat": bom_lat,
            "pickup_lon": bom_lon,
            "drop_lat": bom_lat + 0.1,
            "drop_lon": bom_lon + 0.1,
            "weight_kg": 1000.0,
            "volume_m3": 5.0,
            "temp_controlled": False,
            "hazmat": False,
            "priority": "standard",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["order_id"] == "O0002"
    assert body["replayed"] is False
    assert body["depot"] == "BOM"
    assert body["truck"]["truck_id"] == "T013"
    assert body["driver"]["driver_id"] == "D022"
    assert "score_breakdown" in body

    unroutable = api_client.post(
        "/orders/route",
        json={
            "order_id": "O0026",
            "customer": "Customer B",
            "pickup_lat": bom_lat,
            "pickup_lon": bom_lon,
            "drop_lat": bom_lat + 0.1,
            "drop_lon": bom_lon + 0.1,
            "weight_kg": 9000.0,
            "volume_m3": 30.0,
            "temp_controlled": False,
            "hazmat": False,
            "priority": "standard",
        },
    )
    assert unroutable.status_code == 422
    err = unroutable.json()["error"]
    assert err["code"] == "ORDER_UNROUTABLE"
    assert err["details"]["blocking_rules"] == ["R2"]
