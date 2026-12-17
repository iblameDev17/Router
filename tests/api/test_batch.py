"""API tests for POST /orders/route-batch."""

from __future__ import annotations

from fastapi.testclient import TestClient

from order_routing.constants import DEPOTS


def test_route_batch_mixed_outcomes_and_max_size(api_client: TestClient) -> None:
    bom_lat, bom_lon = DEPOTS["BOM"]
    base = {
        "customer": "Cust",
        "pickup_lat": bom_lat,
        "pickup_lon": bom_lon,
        "drop_lat": bom_lat + 0.05,
        "drop_lon": bom_lon + 0.05,
        "weight_kg": 500.0,
        "volume_m3": 2.0,
        "temp_controlled": False,
        "hazmat": False,
    }
    resp = api_client.post(
        "/orders/route-batch",
        json={
            "orders": [
                {"order_id": "O1", "priority": "standard", **base},
                {"order_id": "O2", "priority": "express", **base},
                {"order_id": "O2", "priority": "express", **base},
                {"order_id": "O_BAD", "weight_kg": 0},
            ]
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"] == {
        "total": 4,
        "routed": 1,
        "unroutable": 1,
        "invalid": 1,
        "duplicates_in_batch": 1,
        "replayed": 0,
    }
    assert [r["order_id"] for r in body["results"]] == ["O1", "O2", "O2", "O_BAD"]

    too_many = api_client.post(
        "/orders/route-batch",
        json={"orders": [{"order_id": f"X{i}"} for i in range(11)]},
    )
    assert too_many.status_code == 400
    assert too_many.json()["error"]["code"] == "BAD_REQUEST"
