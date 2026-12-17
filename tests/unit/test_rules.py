"""Unit tests for pure routing rules R1-R8 and trip estimation."""

from __future__ import annotations

import pytest

from order_routing.domain.rules import (
    DEPOT_MAP,
    RULES,
    check_r1_availability,
    check_r2_capacity,
    check_r3_refrigeration,
    check_r4_hazmat,
    check_r5_licence_class,
    check_r6_same_depot,
    check_r7_driving_hours,
    check_r8_pickup_radius,
    estimate_trip,
    evaluate_rules,
)
from tests.factories import make_driver, make_estimate, make_order, make_snapshot, make_truck


def test_estimate_trip_formula() -> None:
    depot = DEPOT_MAP["BOM"]
    order = make_order(
        pickup_lat=depot.lat,
        pickup_lon=depot.lon,
        drop_lat=depot.lat,
        drop_lon=depot.lon,
    )
    est = estimate_trip(depot, order)
    assert est.depot_to_pickup_km == 0.0
    assert est.pickup_to_drop_km == 0.0
    assert est.total_distance_km == 0.0
    assert est.estimated_hours == 0.5


def test_r1_availability_cases() -> None:
    order = make_order()
    est = make_estimate()
    t = make_truck("T1")
    d = make_driver("D1")

    assert check_r1_availability(order, t, d, make_snapshot((t,), (d,)), est).passed is True
    assert (
        check_r1_availability(
            order, make_truck("T1", status="maintenance"), d, make_snapshot(), est
        ).passed
        is False
    )
    assert (
        check_r1_availability(
            order, t, make_driver("D1", on_duty=False), make_snapshot(), est
        ).passed
        is False
    )
    assert (
        check_r1_availability(
            order, t, d, make_snapshot(busy_truck_ids=frozenset({"T1"})), est
        ).passed
        is False
    )
    assert (
        check_r1_availability(
            order, t, d, make_snapshot(busy_driver_ids=frozenset({"D1"})), est
        ).passed
        is False
    )


def test_r2_capacity_boundary() -> None:
    t = make_truck(capacity_kg=4000.0, capacity_m3=22.0)
    d = make_driver()
    snap = make_snapshot()
    est = make_estimate()

    assert check_r2_capacity(make_order(weight_kg=4000.0, volume_m3=22.0), t, d, snap, est).passed
    assert not check_r2_capacity(
        make_order(weight_kg=4000.1, volume_m3=10.0), t, d, snap, est
    ).passed
    assert not check_r2_capacity(
        make_order(weight_kg=1000.0, volume_m3=22.1), t, d, snap, est
    ).passed


def test_r3_refrigeration() -> None:
    d = make_driver()
    snap = make_snapshot()
    est = make_estimate()

    assert check_r3_refrigeration(
        make_order(temp_controlled=False), make_truck(refrigerated=False), d, snap, est
    ).passed
    assert check_r3_refrigeration(
        make_order(temp_controlled=False), make_truck(refrigerated=True), d, snap, est
    ).passed
    assert check_r3_refrigeration(
        make_order(temp_controlled=True), make_truck(refrigerated=True), d, snap, est
    ).passed
    assert not check_r3_refrigeration(
        make_order(temp_controlled=True), make_truck(refrigerated=False), d, snap, est
    ).passed


def test_r4_hazmat() -> None:
    snap = make_snapshot()
    est = make_estimate()
    non_haz = make_order(hazmat=False)
    haz = make_order(hazmat=True)

    assert check_r4_hazmat(non_haz, make_truck(), make_driver(), snap, est).passed
    assert check_r4_hazmat(
        haz, make_truck(hazmat_approved=True), make_driver(hazmat_certified=True), snap, est
    ).passed
    assert not check_r4_hazmat(
        haz, make_truck(hazmat_approved=False), make_driver(hazmat_certified=True), snap, est
    ).passed
    assert not check_r4_hazmat(
        haz, make_truck(hazmat_approved=True), make_driver(hazmat_certified=False), snap, est
    ).passed


def test_r5_licence_class_boundary() -> None:
    order = make_order()
    snap = make_snapshot()
    est = make_estimate()

    assert check_r5_licence_class(
        order, make_truck(gvw_kg=7500), make_driver(licence_class="LMV"), snap, est
    ).passed
    assert not check_r5_licence_class(
        order, make_truck(gvw_kg=7501), make_driver(licence_class="LMV"), snap, est
    ).passed
    assert check_r5_licence_class(
        order, make_truck(gvw_kg=7501), make_driver(licence_class="HMV"), snap, est
    ).passed


def test_r6_same_depot() -> None:
    order = make_order()
    snap = make_snapshot()
    est = make_estimate()

    assert check_r6_same_depot(
        order, make_truck(depot="DEL"), make_driver(depot="DEL"), snap, est
    ).passed
    assert not check_r6_same_depot(
        order, make_truck(depot="DEL"), make_driver(depot="BOM"), snap, est
    ).passed


def test_r7_driving_hours_boundary() -> None:
    order = make_order()
    t = make_truck()
    snap = make_snapshot()
    est = make_estimate(estimated_hours=2.5)

    assert check_r7_driving_hours(order, t, make_driver(hours_driven_today=6.5), snap, est).passed
    assert not check_r7_driving_hours(
        order, t, make_driver(hours_driven_today=6.51), snap, est
    ).passed


def test_r8_pickup_radius_boundary() -> None:
    order = make_order()
    t = make_truck()
    d = make_driver()
    snap = make_snapshot()

    assert check_r8_pickup_radius(order, t, d, snap, make_estimate(depot_to_pickup_km=100.0)).passed
    assert not check_r8_pickup_radius(
        order, t, d, snap, make_estimate(depot_to_pickup_km=100.01)
    ).passed


def test_evaluate_rules_returns_all_eight() -> None:
    results = evaluate_rules(
        make_order(),
        make_truck(),
        make_driver(),
        make_snapshot(),
        make_estimate(),
    )
    assert tuple(r.code for r in results) == tuple(RULES.keys())
    assert len(results) == 8
    assert all(r.passed for r in results)
    assert pytest.approx(1.5) == make_estimate().estimated_hours
