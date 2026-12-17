"""API concurrency tests firing parallel HTTP requests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from order_routing.constants import DEPOTS


def _payload(order_id: str) -> dict:
    bom_lat, bom_lon = DEPOTS["BOM"]
    return {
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
    }


@pytest.mark.concurrency
def test_parallel_api_same_order_and_competing_orders(api_client: TestClient) -> None:
    def post_same(_i: int) -> int:
        return api_client.post("/orders/route", json=_payload("O_CONC_SAME")).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(post_same, range(8)))

    assert statuses.count(201) == 1
    assert statuses.count(200) == 7

    # BOM has 1 remaining truck (T015), 0 remaining drivers (D022 was just taken by O_CONC_SAME)
    # Competing DEL orders: DEL has 1 available truck (T006) and 2 drivers -> only 1 can win!
    del_lat, del_lon = DEPOTS["DEL"]

    def post_del(idx: int) -> int:
        body = {
            **_payload(f"O_DEL_{idx}"),
            "pickup_lat": del_lat,
            "pickup_lon": del_lon,
            "drop_lat": del_lat + 0.05,
            "drop_lon": del_lon + 0.05,
        }
        return api_client.post("/orders/route", json=body).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        del_statuses = list(pool.map(post_del, range(6)))

    assert del_statuses.count(201) == 1
    assert del_statuses.count(422) == 5
