"""Unit tests for the core routing decision engine."""

from __future__ import annotations

from order_routing.domain.engine import decide
from order_routing.domain.models import RoutedDecision, UnroutableDecision
from tests.factories import make_driver, make_order, make_snapshot, make_truck


def test_decide_picks_lowest_cost_valid_pair() -> None:
    order = make_order(weight_kg=1000.0, volume_m3=5.0, priority="express")
    snap = make_snapshot(
        trucks=(
            make_truck("T_BIG", type="20ft", capacity_kg=7000.0, capacity_m3=38.0),
            make_truck("T_FIT", type="14ft", capacity_kg=1500.0, capacity_m3=8.0),
        ),
        drivers=(
            make_driver("D_LOW", rating=3.8),
            make_driver("D_TOP", rating=4.9),
        ),
    )

    decision = decide(order, snap)
    assert isinstance(decision, RoutedDecision)
    assert decision.truck.truck_id == "T_FIT"
    assert decision.driver.driver_id == "D_TOP"
    assert decision.valid_pairs_considered == 4
    assert "T_FIT" in decision.reason
    assert "D_TOP" in decision.reason


def test_decide_returns_unroutable_when_no_pair_passes() -> None:
    order = make_order(weight_kg=9000.0)
    snap = make_snapshot(trucks=(make_truck(),), drivers=(make_driver(),))

    decision = decide(order, snap)
    assert isinstance(decision, UnroutableDecision)
    assert decision.blocking_rules == ("R2",)
