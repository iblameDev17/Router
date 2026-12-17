"""Rule coverage matrix: ensures every rule code has pass, fail, and boundary cases."""

from __future__ import annotations

import pytest

from order_routing.domain.models import Driver, FleetSnapshot, Order, TripEstimate, Truck
from order_routing.domain.rules import RULES
from tests.factories import make_driver, make_estimate, make_order, make_snapshot, make_truck

RuleCase = tuple[Order, Truck, Driver, FleetSnapshot, TripEstimate, bool]

MATRIX: dict[str, dict[str, RuleCase]] = {
    "R1": {
        "pass": (
            make_order(),
            make_truck("T1"),
            make_driver("D1"),
            make_snapshot(),
            make_estimate(),
            True,
        ),
        "fail": (
            make_order(),
            make_truck("T1", status="maintenance"),
            make_driver("D1"),
            make_snapshot(),
            make_estimate(),
            False,
        ),
        "boundary": (
            make_order(),
            make_truck("T1"),
            make_driver("D1"),
            make_snapshot(busy_truck_ids=frozenset({"T1"})),
            make_estimate(),
            False,
        ),
    },
    "R2": {
        "pass": (
            make_order(weight_kg=3000.0, volume_m3=15.0),
            make_truck(capacity_kg=4000.0, capacity_m3=22.0),
            make_driver(),
            make_snapshot(),
            make_estimate(),
            True,
        ),
        "fail": (
            make_order(weight_kg=4500.0, volume_m3=15.0),
            make_truck(capacity_kg=4000.0, capacity_m3=22.0),
            make_driver(),
            make_snapshot(),
            make_estimate(),
            False,
        ),
        "boundary": (
            make_order(weight_kg=4000.0, volume_m3=22.0),
            make_truck(capacity_kg=4000.0, capacity_m3=22.0),
            make_driver(),
            make_snapshot(),
            make_estimate(),
            True,
        ),
    },
    "R3": {
        "pass": (
            make_order(temp_controlled=True),
            make_truck(refrigerated=True),
            make_driver(),
            make_snapshot(),
            make_estimate(),
            True,
        ),
        "fail": (
            make_order(temp_controlled=True),
            make_truck(refrigerated=False),
            make_driver(),
            make_snapshot(),
            make_estimate(),
            False,
        ),
        "boundary": (
            make_order(temp_controlled=False),
            make_truck(refrigerated=True),
            make_driver(),
            make_snapshot(),
            make_estimate(),
            True,
        ),
    },
    "R4": {
        "pass": (
            make_order(hazmat=True),
            make_truck(hazmat_approved=True),
            make_driver(hazmat_certified=True),
            make_snapshot(),
            make_estimate(),
            True,
        ),
        "fail": (
            make_order(hazmat=True),
            make_truck(hazmat_approved=True),
            make_driver(hazmat_certified=False),
            make_snapshot(),
            make_estimate(),
            False,
        ),
        "boundary": (
            make_order(hazmat=False),
            make_truck(hazmat_approved=False),
            make_driver(hazmat_certified=False),
            make_snapshot(),
            make_estimate(),
            True,
        ),
    },
    "R5": {
        "pass": (
            make_order(),
            make_truck(gvw_kg=12000),
            make_driver(licence_class="HMV"),
            make_snapshot(),
            make_estimate(),
            True,
        ),
        "fail": (
            make_order(),
            make_truck(gvw_kg=7501),
            make_driver(licence_class="LMV"),
            make_snapshot(),
            make_estimate(),
            False,
        ),
        "boundary": (
            make_order(),
            make_truck(gvw_kg=7500),
            make_driver(licence_class="LMV"),
            make_snapshot(),
            make_estimate(),
            True,
        ),
    },
    "R6": {
        "pass": (
            make_order(),
            make_truck(depot="HYD"),
            make_driver(depot="HYD"),
            make_snapshot(),
            make_estimate(),
            True,
        ),
        "fail": (
            make_order(),
            make_truck(depot="HYD"),
            make_driver(depot="BLR"),
            make_snapshot(),
            make_estimate(),
            False,
        ),
        "boundary": (
            make_order(),
            make_truck(depot="DEL"),
            make_driver(depot="DEL"),
            make_snapshot(),
            make_estimate(),
            True,
        ),
    },
    "R7": {
        "pass": (
            make_order(),
            make_truck(),
            make_driver(hours_driven_today=2.0),
            make_snapshot(),
            make_estimate(estimated_hours=3.0),
            True,
        ),
        "fail": (
            make_order(),
            make_truck(),
            make_driver(hours_driven_today=7.6),
            make_snapshot(),
            make_estimate(estimated_hours=1.5),
            False,
        ),
        "boundary": (
            make_order(),
            make_truck(),
            make_driver(hours_driven_today=7.5),
            make_snapshot(),
            make_estimate(estimated_hours=1.5),
            True,
        ),
    },
    "R8": {
        "pass": (
            make_order(),
            make_truck(),
            make_driver(),
            make_snapshot(),
            make_estimate(depot_to_pickup_km=25.0),
            True,
        ),
        "fail": (
            make_order(),
            make_truck(),
            make_driver(),
            make_snapshot(),
            make_estimate(depot_to_pickup_km=100.1),
            False,
        ),
        "boundary": (
            make_order(),
            make_truck(),
            make_driver(),
            make_snapshot(),
            make_estimate(depot_to_pickup_km=100.0),
            True,
        ),
    },
}


def test_every_registered_rule_has_full_matrix() -> None:
    assert set(MATRIX.keys()) == set(RULES.keys())
    for code, cases in MATRIX.items():
        assert {"pass", "fail", "boundary"} <= set(cases.keys()), f"Missing cases for {code}"


@pytest.mark.parametrize("code", sorted(RULES.keys()))
@pytest.mark.parametrize("case_kind", ["pass", "fail", "boundary"])
def test_rule_matrix_execution(code: str, case_kind: str) -> None:
    order, truck, driver, snapshot, estimate, expected = MATRIX[code][case_kind]
    result = RULES[code](order, truck, driver, snapshot, estimate)
    assert result.code == code
    assert result.passed is expected
