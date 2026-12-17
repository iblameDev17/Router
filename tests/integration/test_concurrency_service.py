"""Concurrency integration tests for RoutingService using ThreadPoolExecutor."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from order_routing.constants import DEPOTS
from order_routing.db.connection import connect
from order_routing.db.seed import seed_database
from order_routing.domain.errors import OrderUnroutableError
from order_routing.domain.order_input import OrderIn
from order_routing.services.assignment_service import AssignmentService
from order_routing.services.routing_service import RoutingService
from tests.factories import make_driver, make_truck


def _order(order_id: str) -> OrderIn:
    bom_lat, bom_lon = DEPOTS["BOM"]
    return OrderIn(
        order_id=order_id,
        customer="Cust",
        pickup_lat=bom_lat,
        pickup_lon=bom_lon,
        drop_lat=bom_lat + 0.05,
        drop_lon=bom_lon + 0.05,
        weight_kg=500.0,
        volume_m3=2.0,
        temp_controlled=False,
        hazmat=False,
        priority="standard",
    )


@pytest.mark.concurrency
def test_parallel_same_order_id_creates_only_one_assignment(tmp_path: Path) -> None:
    db_path = tmp_path / "conc_same.db"
    conn = connect(db_path)
    try:
        seed_database(
            conn,
            trucks=[make_truck("T1", depot="BOM")],
            drivers=[make_driver("D1", depot="BOM")],
            findings=[],
        )
    finally:
        conn.close()

    service = RoutingService(db_path)
    assignments = AssignmentService(db_path)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _i: service.route_one(_order("O_SAME")), range(10)))

    created = [r for r in results if not r["replayed"]]
    replayed = [r for r in results if r["replayed"]]
    assert len(created) == 1
    assert len(replayed) == 9
    assert len(assignments.list(status="ACTIVE")) == 1


@pytest.mark.concurrency
def test_parallel_competing_orders_zero_double_bookings(tmp_path: Path) -> None:
    db_path = tmp_path / "conc_compete.db"
    conn = connect(db_path)
    try:
        seed_database(
            conn,
            trucks=[make_truck("T1", depot="BOM")],
            drivers=[make_driver("D1", depot="BOM")],
            findings=[],
        )
    finally:
        conn.close()

    service = RoutingService(db_path)
    assignments = AssignmentService(db_path)

    def try_route(idx: int) -> str:
        try:
            service.route_one(_order(f"O_{idx}"))
            return "ROUTED"
        except OrderUnroutableError:
            return "UNROUTABLE"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(try_route, range(10)))

    assert outcomes.count("ROUTED") == 1
    assert outcomes.count("UNROUTABLE") == 9
    assert len(assignments.list(status="ACTIVE")) == 1
