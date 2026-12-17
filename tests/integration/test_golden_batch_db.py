"""Golden batch DB integration tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from order_routing.constants import DEPOTS
from order_routing.db.connection import connect
from order_routing.db.seed import seed_database
from order_routing.ingest.csv_loader import load_fleet_from_dir, load_orders_csv
from order_routing.services.routing_service import RoutingService
from tests.factories import make_driver, make_truck


@pytest.mark.golden
def test_golden_batch_on_db_and_optional_csv_dataset(tmp_path: Path) -> None:
    del_lat, del_lon = DEPOTS["DEL"]
    bom_lat, bom_lon = DEPOTS["BOM"]
    hyd_lat, hyd_lon = DEPOTS["HYD"]

    db_path = tmp_path / "golden.db"
    conn = connect(db_path)
    try:
        seed_database(
            conn,
            trucks=[
                make_truck(
                    "T006",
                    type="20ft",
                    capacity_kg=7000.0,
                    capacity_m3=38.0,
                    gvw_kg=16000,
                    depot="DEL",
                ),
                make_truck(
                    "T016",
                    type="reefer_hv",
                    capacity_kg=5000.0,
                    capacity_m3=28.0,
                    gvw_kg=12000,
                    refrigerated=True,
                    hazmat_approved=True,
                    depot="BOM",
                ),
                make_truck("T030", type="14ft", capacity_kg=4000.0, capacity_m3=22.0, depot="HYD"),
            ],
            drivers=[
                make_driver("D021", licence_class="HMV", depot="DEL", rating=4.3),
                make_driver(
                    "D022", licence_class="LMV", hazmat_certified=False, depot="BOM", rating=4.8
                ),
                make_driver("D030", licence_class="LMV", depot="HYD", rating=4.5),
            ],
            findings=[],
        )
    finally:
        conn.close()

    routing = RoutingService(db_path)
    batch = routing.route_batch(
        [
            {
                "order_id": "O0019",
                "customer": "Cust 19",
                "pickup_lat": del_lat,
                "pickup_lon": del_lon,
                "drop_lat": del_lat + 0.1,
                "drop_lon": del_lon + 0.1,
                "weight_kg": 6000.0,
                "volume_m3": 30.0,
                "temp_controlled": False,
                "hazmat": False,
                "priority": "standard",
            },
            {
                "order_id": "O0026",
                "customer": "Cust 26",
                "pickup_lat": del_lat,
                "pickup_lon": del_lon,
                "drop_lat": del_lat + 0.1,
                "drop_lon": del_lon + 0.1,
                "weight_kg": 9000.0,
                "volume_m3": 30.0,
                "temp_controlled": False,
                "hazmat": False,
                "priority": "standard",
            },
            {
                "order_id": "O0027",
                "customer": "Cust 27",
                "pickup_lat": bom_lat,
                "pickup_lon": bom_lon,
                "drop_lat": bom_lat + 0.1,
                "drop_lon": bom_lon + 0.1,
                "weight_kg": 500.0,
                "volume_m3": 2.0,
                "temp_controlled": True,
                "hazmat": True,
                "priority": "express",
            },
            {
                "order_id": "O0029",
                "customer": "Cust 29",
                "pickup_lat": hyd_lat,
                "pickup_lon": hyd_lon,
                "drop_lat": del_lat,
                "drop_lon": del_lon,
                "weight_kg": 300.0,
                "volume_m3": 1.5,
                "temp_controlled": False,
                "hazmat": False,
                "priority": "standard",
            },
            {"order_id": "O0028", "weight_kg": 0.0},
            {
                "order_id": "O0019",
                "customer": "Cust 19 dup",
                "pickup_lat": del_lat,
                "pickup_lon": del_lon,
                "drop_lat": del_lat + 0.1,
                "drop_lon": del_lon + 0.1,
                "weight_kg": 6000.0,
                "volume_m3": 30.0,
                "temp_controlled": False,
                "hazmat": False,
                "priority": "standard",
            },
        ]
    )
    assert batch["summary"] == {
        "total": 6,
        "routed": 1,
        "unroutable": 3,
        "invalid": 1,
        "duplicates_in_batch": 1,
        "replayed": 0,
    }

    # If the provided data/ CSVs are present, also pin the full 30-row reference dataset.
    data_dir = Path("data")
    if (data_dir / "orders.csv").exists():
        trucks, drivers, findings = load_fleet_from_dir(data_dir)
        orders, order_findings = load_orders_csv(data_dir / "orders.csv")
        assert len(order_findings) == 2

        full_db = tmp_path / "full_golden.db"
        full_conn = connect(full_db)
        try:
            seed_database(full_conn, trucks, drivers, findings)
        finally:
            full_conn.close()

        full_res = RoutingService(full_db).route_batch([o.model_dump() for o in orders])
        assert full_res["summary"]["routed"] == 16
        assert full_res["summary"]["unroutable"] == 12
