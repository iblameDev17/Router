"""SQLite DDL schema and version management."""

from __future__ import annotations

import sqlite3

SCHEMA_VERSION = "1"

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trucks (
    truck_id        TEXT PRIMARY KEY,
    type            TEXT NOT NULL,
    capacity_kg     REAL NOT NULL CHECK (capacity_kg > 0),
    capacity_m3     REAL NOT NULL CHECK (capacity_m3 > 0),
    gvw_kg          INTEGER NOT NULL CHECK (gvw_kg > 0),
    refrigerated    INTEGER NOT NULL CHECK (refrigerated IN (0, 1)),
    hazmat_approved INTEGER NOT NULL CHECK (hazmat_approved IN (0, 1)),
    depot           TEXT NOT NULL CHECK (depot IN ('DEL', 'BOM', 'BLR', 'HYD')),
    status          TEXT NOT NULL CHECK (status IN ('available', 'maintenance'))
);

CREATE TABLE IF NOT EXISTS drivers (
    driver_id          TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    licence_class      TEXT NOT NULL CHECK (licence_class IN ('LMV', 'HMV')),
    hazmat_certified   INTEGER NOT NULL CHECK (hazmat_certified IN (0, 1)),
    depot              TEXT NOT NULL CHECK (depot IN ('DEL', 'BOM', 'BLR', 'HYD')),
    hours_driven_today REAL NOT NULL CHECK (hours_driven_today >= 0),
    on_duty            INTEGER NOT NULL CHECK (on_duty IN (0, 1)),
    rating             REAL NOT NULL CHECK (rating BETWEEN 1.0 AND 5.0)
);

CREATE TABLE IF NOT EXISTS assignments (
    assignment_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id           TEXT NOT NULL,
    customer           TEXT NOT NULL,
    payload_hash       TEXT NOT NULL,
    order_json         TEXT NOT NULL,
    depot              TEXT NOT NULL,
    truck_id           TEXT NOT NULL REFERENCES trucks(truck_id),
    driver_id          TEXT NOT NULL REFERENCES drivers(driver_id),
    status             TEXT NOT NULL CHECK (status IN ('ACTIVE', 'CANCELLED', 'COMPLETED')),
    depot_to_pickup_km REAL NOT NULL,
    pickup_to_drop_km  REAL NOT NULL,
    estimated_hours    REAL NOT NULL,
    score              REAL NOT NULL,
    score_breakdown    TEXT NOT NULL,
    reason             TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_active_order
    ON assignments(order_id) WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_truck
    ON assignments(truck_id) WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX IF NOT EXISTS ux_active_driver
    ON assignments(driver_id) WHERE status = 'ACTIVE';

CREATE TABLE IF NOT EXISTS routing_events (
    event_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_quality_findings (
    finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL,
    line_no    INTEGER,
    record_id  TEXT,
    severity   TEXT NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'ERROR')),
    code       TEXT NOT NULL,
    message    TEXT NOT NULL
);
"""

DROP_ALL_DDL = """
DROP TABLE IF EXISTS data_quality_findings;
DROP TABLE IF EXISTS routing_events;
DROP TABLE IF EXISTS assignments;
DROP TABLE IF EXISTS drivers;
DROP TABLE IF EXISTS trucks;
DROP TABLE IF EXISTS schema_meta;
"""


def apply_schema(conn: sqlite3.Connection) -> None:
    """Create tables and partial unique indexes if absent, and record schema version."""
    conn.executescript(SCHEMA_DDL)
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('schema_version', ?)",
        (SCHEMA_VERSION,),
    )


def reset_schema(conn: sqlite3.Connection) -> None:
    """Drop all tables and recreate a clean schema (used only for explicit reseed)."""
    conn.executescript(DROP_ALL_DDL)
    apply_schema(conn)
