"""Unit tests for deterministic scoring and tie-breaking."""

from __future__ import annotations

import pytest

from order_routing.domain.models import CandidateEvaluation, ScoreBreakdown
from order_routing.domain.scoring import candidate_sort_key, score_pair
from tests.factories import make_driver, make_estimate, make_order, make_truck


def test_score_prefers_right_sized_non_specialized_truck() -> None:
    order = make_order(weight_kg=1000.0, volume_m3=5.0, temp_controlled=False, hazmat=False)
    est = make_estimate(depot_to_pickup_km=10.0)
    driver = make_driver(rating=4.5, hazmat_certified=False, licence_class="LMV")

    small = make_truck("T1", capacity_kg=1500.0, capacity_m3=8.0)
    large_reefer = make_truck(
        "T2", capacity_kg=7000.0, capacity_m3=38.0, refrigerated=True, hazmat_approved=True
    )

    assert (
        score_pair(order, small, driver, est).total
        < score_pair(order, large_reefer, driver, est).total
    )


def test_express_weights_driver_rating_4x_higher() -> None:
    truck = make_truck()
    est = make_estimate()
    top = make_driver("D1", rating=5.0)
    low = make_driver("D2", rating=4.0)

    std_diff = (
        score_pair(make_order(priority="standard"), truck, low, est).driver_cost
        - score_pair(make_order(priority="standard"), truck, top, est).driver_cost
    )
    exp_diff = (
        score_pair(make_order(priority="express"), truck, low, est).driver_cost
        - score_pair(make_order(priority="express"), truck, top, est).driver_cost
    )

    assert exp_diff == pytest.approx(4.0 * std_diff)


def test_candidate_sort_key_tie_breaks() -> None:
    est = make_estimate()
    c1 = CandidateEvaluation(
        truck=make_truck("T002"),
        driver=make_driver("D001"),
        estimate=est,
        rule_results=(),
        score_breakdown=ScoreBreakdown(truck_cost=10.0, driver_cost=5.0),
    )
    c2 = CandidateEvaluation(
        truck=make_truck("T001"),
        driver=make_driver("D002"),
        estimate=est,
        rule_results=(),
        score_breakdown=ScoreBreakdown(truck_cost=10.0, driver_cost=5.0),
    )
    c3 = CandidateEvaluation(
        truck=make_truck("T003"),
        driver=make_driver("D003"),
        estimate=est,
        rule_results=(),
        score_breakdown=ScoreBreakdown(truck_cost=9.0, driver_cost=6.0),
    )

    ordered = sorted([c1, c2, c3], key=candidate_sort_key)
    # c3 has lower truck_cost (9.0 vs 10.0) on identical total 15.0; c2 beats c1 on truck_id.
    assert [c.truck.truck_id for c in ordered] == ["T003", "T001", "T002"]


def test_candidate_sort_key_requires_score_breakdown() -> None:
    c = CandidateEvaluation(
        truck=make_truck(),
        driver=make_driver(),
        estimate=make_estimate(),
        rule_results=(),
        score_breakdown=None,
    )
    with pytest.raises(ValueError, match="score breakdown"):
        candidate_sort_key(c)
