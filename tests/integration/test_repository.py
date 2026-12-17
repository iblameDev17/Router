"""Integration tests for SQLite repository and partial unique indexes."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from order_routing.db import repository
from order_routing.db.connection import connect, immediate_tx
from order_routing.db.schema import apply_schema
from tests.factories import make_driver, make_truck


def _setup_db(db_path: Path) -> sqlite3.Connection:
    conn = connect(db_path)
    apply_schema(conn)
    with immediate_tx(conn):
        repository.insert_trucks(
            conn, [make_truck("T1", depot="BOM"), make_truck("T2", depot="BOM")]
        )
        repository.insert_drivers(
            conn, [make_driver("D1", depot="BOM"), make_driver("D2", depot="BOM")]
        )
    return conn


def test_partial_unique_indexes_prevent_double_booking(tmp_path: Path) -> None:
    conn = _setup_db(tmp_path / "repo.db")
    try:
        with immediate_tx(conn):
            repository.insert_assignment(
                conn,
                order_id="O1",
                customer="Cust",
                payload_hash="h1",
                order_json={"order_id": "O1"},
                depot="BOM",
                truck_id="T1",
                driver_id="D1",
                depot_to_pickup_km=5.0,
                pickup_to_drop_km=10.0,
                estimated_hours=0.88,
                score=10.0,
                score_breakdown={"truck_cost": 7.0, "driver_cost": 3.0},
                reason="ok",
                created_at="2026-01-01T00:00:00+00:00",
            )

        # Duplicate ACTIVE order_id
        with pytest.raises(sqlite3.IntegrityError), immediate_tx(conn):
            repository.insert_assignment(
                conn,
                order_id="O1",
                customer="Cust",
                payload_hash="h1",
                order_json={"order_id": "O1"},
                depot="BOM",
                truck_id="T2",
                driver_id="D2",
                depot_to_pickup_km=5.0,
                pickup_to_drop_km=10.0,
                estimated_hours=0.88,
                score=10.0,
                score_breakdown={"truck_cost": 7.0, "driver_cost": 3.0},
                reason="ok",
                created_at="2026-01-01T00:00:00+00:00",
            )

        # Duplicate ACTIVE truck_id
        with pytest.raises(sqlite3.IntegrityError), immediate_tx(conn):
            repository.insert_assignment(
                conn,
                order_id="O2",
                customer="Cust",
                payload_hash="h2",
                order_json={"order_id": "O2"},
                depot="BOM",
                truck_id="T1",
                driver_id="D2",
                depot_to_pickup_km=5.0,
                pickup_to_drop_km=10.0,
                estimated_hours=0.88,
                score=10.0,
                score_breakdown={"truck_cost": 7.0, "driver_cost": 3.0},
                reason="ok",
                created_at="2026-01-01T00:00:00+00:00",
            )

        # Duplicate ACTIVE driver_id
        with pytest.raises(sqlite3.IntegrityError), immediate_tx(conn):
            repository.insert_assignment(
                conn,
                order_id="O3",
                customer="Cust",
                payload_hash="h3",
                order_json={"order_id": "O3"},
                depot="BOM",
                truck_id="T2",
                driver_id="D1",
                depot_to_pickup_km=5.0,
                pickup_to_drop_km=10.0,
                estimated_hours=0.88,
                score=10.0,
                score_breakdown={"truck_cost": 7.0, "driver_cost": 3.0},
                reason="ok",
                created_at="2026-01-01T00:00:00+00:00",
            )
    finally:
        conn.close()


def test_fleet_queries_and_snapshot(tmp_path: Path) -> None:
    conn = _setup_db(tmp_path / "fleet.db")
    try:
        with immediate_tx(conn):
            aid = repository.insert_assignment(
                conn,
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

        assert repository.ping(conn) == {"trucks": 2, "drivers": 2, "active_assignments": 1}
        avail_trucks = repository.list_trucks(conn, depot="BOM", available_only=True)
        assert [t["truck_id"] for t in avail_trucks] == ["T2"]

        all_drivers = repository.list_drivers(conn)
        assert all_drivers[0]["assigned_order_id"] == "O1"
        assert all_drivers[0]["is_available"] is False
        assert all_drivers[1]["is_available"] is True

        snap = repository.load_fleet_snapshot(conn)
        assert snap.busy_truck_ids == frozenset({"T1"})
        assert snap.busy_driver_ids == frozenset({"D1"})

        with immediate_tx(conn):
            repository.update_assignment_status(conn, aid, "COMPLETED", "2026-01-01T02:00:00+00:00")
            new_hours = repository.add_driver_hours(conn, "D1", 1.5)
        assert new_hours == pytest.approx(1.5)
    finally:
        conn.close()
