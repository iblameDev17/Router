"""Plain-SQL repository for fleet, assignments, events, and data-quality findings."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from typing import Any

from order_routing.domain.models import Driver, FleetSnapshot, Truck


def _row_to_truck(row: sqlite3.Row) -> Truck:
    return Truck(
        truck_id=str(row["truck_id"]),
        type=str(row["type"]),
        capacity_kg=float(row["capacity_kg"]),
        capacity_m3=float(row["capacity_m3"]),
        gvw_kg=int(row["gvw_kg"]),
        refrigerated=bool(row["refrigerated"]),
        hazmat_approved=bool(row["hazmat_approved"]),
        depot=str(row["depot"]),
        status=str(row["status"]),
    )


def _row_to_driver(row: sqlite3.Row) -> Driver:
    return Driver(
        driver_id=str(row["driver_id"]),
        name=str(row["name"]),
        licence_class=str(row["licence_class"]),
        hazmat_certified=bool(row["hazmat_certified"]),
        depot=str(row["depot"]),
        hours_driven_today=float(row["hours_driven_today"]),
        on_duty=bool(row["on_duty"]),
        rating=float(row["rating"]),
    )


def _row_to_assignment(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "assignment_id": int(row["assignment_id"]),
        "order_id": str(row["order_id"]),
        "customer": str(row["customer"]),
        "payload_hash": str(row["payload_hash"]),
        "order_json": json.loads(str(row["order_json"])),
        "depot": str(row["depot"]),
        "truck_id": str(row["truck_id"]),
        "driver_id": str(row["driver_id"]),
        "status": str(row["status"]),
        "depot_to_pickup_km": float(row["depot_to_pickup_km"]),
        "pickup_to_drop_km": float(row["pickup_to_drop_km"]),
        "estimated_hours": float(row["estimated_hours"]),
        "score": float(row["score"]),
        "score_breakdown": json.loads(str(row["score_breakdown"])),
        "reason": str(row["reason"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def ping(conn: sqlite3.Connection) -> dict[str, int]:
    """Return fleet and active assignment counts for health checks."""
    trucks = int(conn.execute("SELECT COUNT(*) FROM trucks").fetchone()[0])
    drivers = int(conn.execute("SELECT COUNT(*) FROM drivers").fetchone()[0])
    active = int(
        conn.execute("SELECT COUNT(*) FROM assignments WHERE status = 'ACTIVE'").fetchone()[0]
    )
    return {"trucks": trucks, "drivers": drivers, "active_assignments": active}


def is_seeded(conn: sqlite3.Connection) -> bool:
    """Return True if the database has already been seeded."""
    row = conn.execute("SELECT value FROM schema_meta WHERE key = 'seeded_at'").fetchone()
    return row is not None


def mark_seeded(conn: sqlite3.Connection, timestamp: str) -> None:
    """Record the initial seed timestamp in schema_meta."""
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('seeded_at', ?)",
        (timestamp,),
    )


def insert_trucks(conn: sqlite3.Connection, trucks: Sequence[Truck]) -> None:
    """Insert initial truck rows."""
    conn.executemany(
        """
        INSERT INTO trucks (
            truck_id, type, capacity_kg, capacity_m3, gvw_kg,
            refrigerated, hazmat_approved, depot, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                t.truck_id,
                t.type,
                t.capacity_kg,
                t.capacity_m3,
                t.gvw_kg,
                int(t.refrigerated),
                int(t.hazmat_approved),
                t.depot,
                t.status,
            )
            for t in trucks
        ],
    )


def insert_drivers(conn: sqlite3.Connection, drivers: Sequence[Driver]) -> None:
    """Insert initial driver rows."""
    conn.executemany(
        """
        INSERT INTO drivers (
            driver_id, name, licence_class, hazmat_certified,
            depot, hours_driven_today, on_duty, rating
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                d.driver_id,
                d.name,
                d.licence_class,
                int(d.hazmat_certified),
                d.depot,
                d.hours_driven_today,
                int(d.on_duty),
                d.rating,
            )
            for d in drivers
        ],
    )


def insert_data_quality_findings(conn: sqlite3.Connection, findings: Sequence[Any]) -> None:
    """Persist data-quality findings."""
    conn.executemany(
        """
        INSERT INTO data_quality_findings (
            source, line_no, record_id, severity, code, message
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (
                f.source,
                f.line_no,
                f.record_id,
                f.severity,
                f.code,
                f.message,
            )
            for f in findings
        ],
    )


def list_data_quality_findings(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all stored data-quality findings ordered by finding_id."""
    rows = conn.execute(
        """
        SELECT finding_id, source, line_no, record_id, severity, code, message
        FROM data_quality_findings
        ORDER BY finding_id ASC
        """
    ).fetchall()
    return [
        {
            "finding_id": int(r["finding_id"]),
            "source": str(r["source"]),
            "line_no": int(r["line_no"]) if r["line_no"] is not None else None,
            "record_id": str(r["record_id"]) if r["record_id"] is not None else None,
            "severity": str(r["severity"]),
            "code": str(r["code"]),
            "message": str(r["message"]),
        }
        for r in rows
    ]


def load_fleet_snapshot(conn: sqlite3.Connection) -> FleetSnapshot:
    """Load current trucks, drivers, and active truck/driver reservations."""
    trucks = tuple(
        _row_to_truck(r) for r in conn.execute("SELECT * FROM trucks ORDER BY truck_id").fetchall()
    )
    drivers = tuple(
        _row_to_driver(r)
        for r in conn.execute("SELECT * FROM drivers ORDER BY driver_id").fetchall()
    )
    active_rows = conn.execute(
        "SELECT truck_id, driver_id FROM assignments WHERE status = 'ACTIVE'"
    ).fetchall()
    busy_trucks = frozenset(str(r["truck_id"]) for r in active_rows)
    busy_drivers = frozenset(str(r["driver_id"]) for r in active_rows)
    return FleetSnapshot(
        trucks=trucks,
        drivers=drivers,
        busy_truck_ids=busy_trucks,
        busy_driver_ids=busy_drivers,
    )


def get_truck_by_id(conn: sqlite3.Connection, truck_id: str) -> Truck | None:
    """Fetch a single truck by ID."""
    row = conn.execute("SELECT * FROM trucks WHERE truck_id = ?", (truck_id,)).fetchone()
    return _row_to_truck(row) if row is not None else None


def get_driver_by_id(conn: sqlite3.Connection, driver_id: str) -> Driver | None:
    """Fetch a single driver by ID."""
    row = conn.execute("SELECT * FROM drivers WHERE driver_id = ?", (driver_id,)).fetchone()
    return _row_to_driver(row) if row is not None else None


def list_trucks(
    conn: sqlite3.Connection,
    *,
    depot: str | None = None,
    available_only: bool = False,
) -> list[dict[str, Any]]:
    """List trucks with current active assignment info and availability flag."""
    rows = conn.execute(
        """
        SELECT t.*, a.order_id AS assigned_order_id
        FROM trucks t
        LEFT JOIN assignments a
            ON a.truck_id = t.truck_id AND a.status = 'ACTIVE'
        WHERE (? IS NULL OR t.depot = ?)
          AND (? = 0 OR (t.status = 'available' AND a.order_id IS NULL))
        ORDER BY t.truck_id ASC
        """,
        (depot, depot, int(available_only)),
    ).fetchall()
    return [
        {
            "truck_id": str(r["truck_id"]),
            "type": str(r["type"]),
            "capacity_kg": float(r["capacity_kg"]),
            "capacity_m3": float(r["capacity_m3"]),
            "gvw_kg": int(r["gvw_kg"]),
            "refrigerated": bool(r["refrigerated"]),
            "hazmat_approved": bool(r["hazmat_approved"]),
            "depot": str(r["depot"]),
            "status": str(r["status"]),
            "assigned_order_id": r["assigned_order_id"],
            "is_available": r["status"] == "available" and r["assigned_order_id"] is None,
        }
        for r in rows
    ]


def list_drivers(
    conn: sqlite3.Connection,
    *,
    depot: str | None = None,
    available_only: bool = False,
) -> list[dict[str, Any]]:
    """List drivers with current active assignment info and availability flag."""
    rows = conn.execute(
        """
        SELECT d.*, a.order_id AS assigned_order_id
        FROM drivers d
        LEFT JOIN assignments a
            ON a.driver_id = d.driver_id AND a.status = 'ACTIVE'
        WHERE (? IS NULL OR d.depot = ?)
          AND (? = 0 OR (d.on_duty = 1 AND a.order_id IS NULL))
        ORDER BY d.driver_id ASC
        """,
        (depot, depot, int(available_only)),
    ).fetchall()
    return [
        {
            "driver_id": str(r["driver_id"]),
            "name": str(r["name"]),
            "licence_class": str(r["licence_class"]),
            "hazmat_certified": bool(r["hazmat_certified"]),
            "depot": str(r["depot"]),
            "hours_driven_today": float(r["hours_driven_today"]),
            "on_duty": bool(r["on_duty"]),
            "rating": float(r["rating"]),
            "assigned_order_id": r["assigned_order_id"],
            "is_available": bool(r["on_duty"]) and r["assigned_order_id"] is None,
        }
        for r in rows
    ]


def get_latest_assignment_for_order(
    conn: sqlite3.Connection,
    order_id: str,
) -> dict[str, Any] | None:
    """Return the most recent assignment row for an order_id, if any."""
    row = conn.execute(
        """
        SELECT * FROM assignments
        WHERE order_id = ?
        ORDER BY assignment_id DESC
        LIMIT 1
        """,
        (order_id,),
    ).fetchone()
    return _row_to_assignment(row) if row is not None else None


def list_assignments(
    conn: sqlite3.Connection,
    *,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """List assignments optionally filtered by lifecycle status."""
    if status is not None:
        rows = conn.execute(
            "SELECT * FROM assignments WHERE status = ? ORDER BY assignment_id DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM assignments ORDER BY assignment_id DESC").fetchall()
    return [_row_to_assignment(r) for r in rows]


def insert_assignment(
    conn: sqlite3.Connection,
    *,
    order_id: str,
    customer: str,
    payload_hash: str,
    order_json: dict[str, Any],
    depot: str,
    truck_id: str,
    driver_id: str,
    depot_to_pickup_km: float,
    pickup_to_drop_km: float,
    estimated_hours: float,
    score: float,
    score_breakdown: dict[str, float],
    reason: str,
    created_at: str,
) -> int:
    """Insert a new ACTIVE assignment and return its assignment_id."""
    cursor = conn.execute(
        """
        INSERT INTO assignments (
            order_id, customer, payload_hash, order_json, depot,
            truck_id, driver_id, status, depot_to_pickup_km, pickup_to_drop_km,
            estimated_hours, score, score_breakdown, reason, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            order_id,
            customer,
            payload_hash,
            json.dumps(order_json, sort_keys=True, separators=(",", ":")),
            depot,
            truck_id,
            driver_id,
            depot_to_pickup_km,
            pickup_to_drop_km,
            estimated_hours,
            score,
            json.dumps(score_breakdown, sort_keys=True, separators=(",", ":")),
            reason,
            created_at,
            created_at,
        ),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("Failed to retrieve inserted assignment_id")
    return int(cursor.lastrowid)


def update_assignment_status(
    conn: sqlite3.Connection,
    assignment_id: int,
    status: str,
    updated_at: str,
) -> None:
    """Update assignment status and updated_at timestamp."""
    conn.execute(
        "UPDATE assignments SET status = ?, updated_at = ? WHERE assignment_id = ?",
        (status, updated_at, assignment_id),
    )


def add_driver_hours(
    conn: sqlite3.Connection,
    driver_id: str,
    delta_hours: float,
) -> float:
    """Increment driver.hours_driven_today and return the updated total."""
    conn.execute(
        "UPDATE drivers SET hours_driven_today = hours_driven_today + ? WHERE driver_id = ?",
        (delta_hours, driver_id),
    )
    row = conn.execute(
        "SELECT hours_driven_today FROM drivers WHERE driver_id = ?",
        (driver_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"Driver {driver_id!r} not found")
    return float(row["hours_driven_today"])


def insert_routing_event(
    conn: sqlite3.Connection,
    *,
    order_id: str,
    event_type: str,
    payload: dict[str, Any],
    created_at: str,
) -> None:
    """Append an audit event to routing_events."""
    conn.execute(
        """
        INSERT INTO routing_events (order_id, event_type, payload, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (
            order_id,
            event_type,
            json.dumps(payload, sort_keys=True, separators=(",", ":")),
            created_at,
        ),
    )
