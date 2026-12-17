"""Integration tests for first-start seeding, restart persistence, and reseed."""

from __future__ import annotations

from pathlib import Path

import pytest

from order_routing.db import repository
from order_routing.db.connection import connect, immediate_tx
from order_routing.db.seed import EmptyFleetError, seed_database
from order_routing.ingest.report import DataQualityFinding
from tests.factories import make_driver, make_truck


def test_seed_persists_across_restart_and_reseed_wipes(tmp_path: Path) -> None:
    db_path = tmp_path / "state.db"
    trucks = [make_truck("T1", depot="BOM")]
    drivers = [make_driver("D1", depot="BOM", hours_driven_today=1.0)]
    findings = [
        DataQualityFinding(
            source="drivers.csv",
            line_no=None,
            record_id="BOM",
            severity="WARNING",
            code="DEPOT_NO_HAZMAT_DRIVER",
            message="No hazmat driver",
        )
    ]

    conn1 = connect(db_path)
    try:
        assert seed_database(conn1, trucks, drivers, findings, reseed=False) is True
        with immediate_tx(conn1):
            repository.insert_assignment(
                conn1,
                order_id="O1",
                customer="Cust",
                payload_hash="h1",
                order_json={"order_id": "O1"},
                depot="BOM",
                truck_id="T1",
                driver_id="D1",
                depot_to_pickup_km=5.0,
                pickup_to_drop_km=10.0,
                estimated_hours=1.5,
                score=10.0,
                score_breakdown={"truck_cost": 7.0, "driver_cost": 3.0},
                reason="ok",
                created_at="2026-01-01T00:00:00+00:00",
            )
            repository.add_driver_hours(conn1, "D1", 2.0)
    finally:
        conn1.close()

    # Simulated restart: reseed=False must NOT overwrite assignments or driver hours
    conn2 = connect(db_path)
    try:
        assert seed_database(conn2, trucks, drivers, findings, reseed=False) is False
        assert repository.get_latest_assignment_for_order(conn2, "O1") is not None
        driver = repository.get_driver_by_id(conn2, "D1")
        assert driver is not None
        assert driver.hours_driven_today == pytest.approx(3.0)
        assert len(repository.list_data_quality_findings(conn2)) == 1

        # Explicit reseed=True wipes assignments and restores CSV state
        assert seed_database(conn2, trucks, drivers, findings, reseed=True) is True
        assert repository.get_latest_assignment_for_order(conn2, "O1") is None
        driver_after = repository.get_driver_by_id(conn2, "D1")
        assert driver_after is not None
        assert driver_after.hours_driven_today == pytest.approx(1.0)
    finally:
        conn2.close()


def test_seed_fails_fast_on_empty_fleet(tmp_path: Path) -> None:
    conn = connect(tmp_path / "empty.db")
    try:
        with pytest.raises(EmptyFleetError):
            seed_database(conn, [], [make_driver("D1")], [], reseed=False)
        with pytest.raises(EmptyFleetError):
            seed_database(conn, [make_truck("T1")], [], [], reseed=False)
    finally:
        conn.close()
