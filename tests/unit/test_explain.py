"""Unit tests for the unroutable explanation funnel."""

from __future__ import annotations

from order_routing.constants import DEPOTS
from order_routing.domain.explain import explain_unroutable
from order_routing.domain.rules import DEPOT_MAP, estimate_trip
from tests.factories import make_driver, make_order, make_snapshot, make_truck


def _estimates(order):
    return {code: estimate_trip(depot, order) for code, depot in DEPOT_MAP.items()}


def test_funnel_r8_no_depot_in_range() -> None:
    order = make_order(pickup_lat=0.0, pickup_lon=0.0, drop_lat=0.1, drop_lon=0.1)
    decision = explain_unroutable(order, make_snapshot(), _estimates(order))
    assert decision.blocking_rules == ("R8",)


def test_funnel_r2_over_max_capacity() -> None:
    order = make_order(weight_kg=9000.0, volume_m3=10.0)
    snap = make_snapshot(trucks=(make_truck(capacity_kg=7000.0),), drivers=(make_driver(),))
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R2",)


def test_funnel_r1_no_available_trucks() -> None:
    order = make_order(weight_kg=500.0)
    snap = make_snapshot(
        trucks=(make_truck("T1", status="maintenance"),),
        drivers=(make_driver("D1"),),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R1",)


def test_funnel_r1_r2_available_trucks_too_small() -> None:
    order = make_order(weight_kg=5000.0)
    snap = make_snapshot(
        trucks=(
            make_truck("T1", capacity_kg=7000.0, status="maintenance"),
            make_truck("T2", capacity_kg=2000.0, status="available"),
        ),
        drivers=(make_driver("D1"),),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R1", "R2")


def test_funnel_r3_no_refrigerated_truck() -> None:
    order = make_order(temp_controlled=True)
    snap = make_snapshot(trucks=(make_truck(refrigerated=False),), drivers=(make_driver(),))
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R3",)


def test_funnel_r4_no_hazmat_truck() -> None:
    order = make_order(hazmat=True)
    snap = make_snapshot(trucks=(make_truck(hazmat_approved=False),), drivers=(make_driver(),))
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R4",)


def test_funnel_r1_no_available_drivers() -> None:
    order = make_order()
    snap = make_snapshot(
        trucks=(make_truck("T1"),),
        drivers=(make_driver("D1", on_duty=False),),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R1",)


def test_funnel_r4_no_hazmat_driver() -> None:
    order = make_order(hazmat=True)
    snap = make_snapshot(
        trucks=(make_truck("T1", hazmat_approved=True),),
        drivers=(make_driver("D1", hazmat_certified=False),),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R4",)


def test_funnel_r5_no_hmv_driver() -> None:
    order = make_order()
    snap = make_snapshot(
        trucks=(make_truck("T1", gvw_kg=12000),),
        drivers=(make_driver("D1", licence_class="LMV"),),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R5",)


def test_funnel_r7_no_driver_with_hours() -> None:
    bom_lat, bom_lon = DEPOTS["BOM"]
    order = make_order(pickup_lat=bom_lat, pickup_lon=bom_lon, drop_lat=bom_lat, drop_lon=bom_lon)
    snap = make_snapshot(
        trucks=(make_truck("T1"),),
        drivers=(make_driver("D1", hours_driven_today=8.6),),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R7",)


def test_funnel_r5_and_r7_combined() -> None:
    bom_lat, bom_lon = DEPOTS["BOM"]
    order = make_order(pickup_lat=bom_lat, pickup_lon=bom_lon, drop_lat=bom_lat, drop_lon=bom_lon)
    snap = make_snapshot(
        trucks=(make_truck("T1", gvw_kg=12000),),
        drivers=(
            make_driver("D1", licence_class="HMV", hours_driven_today=8.8),
            make_driver("D2", licence_class="LMV", hours_driven_today=0.0),
        ),
    )
    decision = explain_unroutable(order, snap, _estimates(order))
    assert decision.blocking_rules == ("R5", "R7")
