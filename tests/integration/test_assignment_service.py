"""Integration tests for AssignmentService lifecycle and FleetService."""

from __future__ import annotations

from pathlib import Path

import pytest

from order_routing.constants import DEPOTS
from order_routing.db.connection import connect
from order_routing.db.seed import seed_database
from order_routing.domain.errors import AssignmentNotFoundError, InvalidStateTransitionError
from order_routing.domain.order_input import OrderIn
from order_routing.ingest.report import DataQualityFinding
from order_routing.services.assignment_service import AssignmentService
from order_routing.services.fleet_service import FleetService
from order_routing.services.routing_service import RoutingService
from tests.factories import make_driver, make_truck


def _setup_services(tmp_path: Path) -> tuple[RoutingService, AssignmentService, FleetService]:
    db_path = tmp_path / "svc.db"
    conn = connect(db_path)
    try:
        seed_database(
            conn,
            trucks=[make_truck("T1", depot="BOM")],
            drivers=[make_driver("D1", depot="BOM", hours_driven_today=1.0)],
            findings=[
                DataQualityFinding(
                    source="drivers.csv",
                    line_no=None,
                    record_id="BOM",
                    severity="WARNING",
                    code="DEPOT_NO_HAZMAT_DRIVER",
                    message="No hazmat",
                )
            ],
        )
    finally:
        conn.close()
    return RoutingService(db_path), AssignmentService(db_path), FleetService(db_path)


def _sample_order(order_id: str = "O1") -> OrderIn:
    bom_lat, bom_lon = DEPOTS["BOM"]
    return OrderIn(
        order_id=order_id,
        customer="Cust",
        pickup_lat=bom_lat,
        pickup_lon=bom_lon,
        drop_lat=bom_lat + 0.1,
        drop_lon=bom_lon + 0.1,
        weight_kg=500.0,
        volume_m3=2.0,
        temp_controlled=False,
        hazmat=False,
        priority="standard",
    )


def test_assignment_complete_and_idempotency(tmp_path: Path) -> None:
    routing, assignments, fleet = _setup_services(tmp_path)

    with pytest.raises(AssignmentNotFoundError):
        assignments.get("UNKNOWN")

    routed = routing.route_one(_sample_order("O1"))
    est_hours = routed["estimated_hours"]

    assert fleet.health()["active_assignments"] == 1
    assert fleet.list_trucks(depot="BOM", available_only=True) == []
    assert fleet.list_drivers(depot="BOM", available_only=True) == []
    assert fleet.get_data_quality()["by_severity"]["WARNING"] == 1

    completed = assignments.complete("O1")
    assert completed["status"] == "COMPLETED"
    expected_hours = 1.0 + completed["estimated_hours"]
    assert completed["driver_hours_driven_today"] == pytest.approx(expected_hours, abs=1e-3)
    assert est_hours > 0

    # Idempotent repeat complete must NOT add hours twice
    completed_again = assignments.complete("O1")
    assert completed_again["driver_hours_driven_today"] == pytest.approx(expected_hours, abs=1e-3)

    with pytest.raises(InvalidStateTransitionError):
        assignments.cancel("O1")

    assert len(assignments.list(status="COMPLETED")) == 1


def test_assignment_cancel_and_idempotency(tmp_path: Path) -> None:
    routing, assignments, fleet = _setup_services(tmp_path)
    routing.route_one(_sample_order("O1"))

    cancelled = assignments.cancel("O1")
    assert cancelled["status"] == "CANCELLED"
    assert assignments.cancel("O1")["status"] == "CANCELLED"

    # Driver hours remain unchanged at 1.0 and truck/driver are available again
    drivers = fleet.list_drivers(available_only=True)
    assert len(drivers) == 1
    assert drivers[0]["hours_driven_today"] == pytest.approx(1.0)

    with pytest.raises(InvalidStateTransitionError):
        assignments.complete("O1")
