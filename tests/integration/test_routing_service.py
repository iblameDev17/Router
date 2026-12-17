"""Integration tests for RoutingService (transactions, idempotency, retries, batch)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from order_routing.constants import DEPOTS
from order_routing.db.connection import connect
from order_routing.db.seed import seed_database
from order_routing.domain.errors import (
    IdempotencyConflictError,
    InvalidStateTransitionError,
    OrderUnroutableError,
    ServiceBusyError,
)
from order_routing.domain.order_input import OrderIn
from order_routing.services.assignment_service import AssignmentService
from order_routing.services.routing_service import RoutingService
from tests.factories import make_driver, make_truck


def _order_in(order_id: str = "O0001", **overrides: Any) -> OrderIn:
    bom_lat, bom_lon = DEPOTS["BOM"]
    payload: dict[str, Any] = {
        "order_id": order_id,
        "customer": "Acme",
        "pickup_lat": bom_lat,
        "pickup_lon": bom_lon,
        "drop_lat": bom_lat + 0.1,
        "drop_lon": bom_lon + 0.1,
        "weight_kg": 1000.0,
        "volume_m3": 5.0,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard",
    }
    payload.update(overrides)
    return OrderIn(**payload)


def _seed_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "routing.db"
    conn = connect(db_path)
    try:
        seed_database(
            conn,
            trucks=[
                make_truck("T1", depot="BOM", capacity_kg=4000.0, capacity_m3=22.0),
                make_truck("T2", depot="BOM", capacity_kg=7000.0, capacity_m3=38.0),
            ],
            drivers=[
                make_driver("D1", depot="BOM", rating=4.8),
                make_driver("D2", depot="BOM", rating=4.2),
            ],
            findings=[],
        )
    finally:
        conn.close()
    return db_path


def test_route_one_idempotency_conflict_and_reroute(tmp_path: Path) -> None:
    db_path = _seed_db(tmp_path)
    routing = RoutingService(db_path)
    assignments = AssignmentService(db_path)

    order = _order_in("O1")
    first = routing.route_one(order)
    assert first["replayed"] is False
    assert first["status"] == "ACTIVE"

    replay = routing.route_one(order)
    assert replay["replayed"] is True
    assert replay["truck"]["truck_id"] == first["truck"]["truck_id"]

    with pytest.raises(IdempotencyConflictError):
        routing.route_one(_order_in("O1", weight_kg=1500.0))

    # Cancel -> re-routing is allowed
    assignments.cancel("O1")
    rerouted = routing.route_one(_order_in("O1", weight_kg=1500.0))
    assert rerouted["replayed"] is False

    # Complete -> re-routing is forbidden
    assignments.complete("O1")
    with pytest.raises(InvalidStateTransitionError):
        routing.route_one(_order_in("O1", weight_kg=1500.0))


def test_route_one_unroutable_and_retry_exhaustion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = _seed_db(tmp_path)
    routing = RoutingService(db_path)

    with pytest.raises(OrderUnroutableError) as exc_info:
        routing.route_one(_order_in("O_BIG", weight_kg=9500.0))
    assert exc_info.value.details["blocking_rules"] == ["R2"]

    def always_fail(*_args: Any, **_kwargs: Any) -> int:
        raise sqlite3.IntegrityError("simulated race")

    monkeypatch.setattr("order_routing.db.repository.insert_assignment", always_fail)
    with pytest.raises(ServiceBusyError):
        routing.route_one(_order_in("O_RACE"))


def test_route_batch_preserves_input_order_and_prioritizes_express(tmp_path: Path) -> None:
    db_path = tmp_path / "batch.db"
    conn = connect(db_path)
    try:
        # Only 1 truck & 1 driver: express order must win even if listed second!
        seed_database(
            conn,
            trucks=[make_truck("T1", depot="BOM", capacity_kg=4000.0, capacity_m3=22.0)],
            drivers=[make_driver("D1", depot="BOM")],
            findings=[],
        )
    finally:
        conn.close()

    routing = RoutingService(db_path)
    batch = routing.route_batch(
        [
            _order_in("O_STD", priority="standard").model_dump(),
            _order_in("O_EXP", priority="express").model_dump(),
            _order_in("O_EXP", priority="express").model_dump(),  # duplicate in batch
            {"order_id": "O_BAD", "weight_kg": -5},  # invalid item
        ]
    )

    assert batch["summary"] == {
        "total": 4,
        "routed": 1,
        "unroutable": 1,
        "invalid": 1,
        "duplicates_in_batch": 1,
        "replayed": 0,
    }
    assert [r["order_id"] for r in batch["results"]] == ["O_STD", "O_EXP", "O_EXP", "O_BAD"]
    assert [r["outcome"] for r in batch["results"]] == [
        "UNROUTABLE",
        "ROUTED",
        "DUPLICATE_IN_BATCH",
        "INVALID",
    ]
