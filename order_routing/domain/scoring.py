"""Deterministic cost scoring and tie-breaking for valid pairs."""

from __future__ import annotations

from order_routing.constants import (
    HMV_GVW_THRESHOLD_KG,
    MAX_DRIVER_HOURS_PER_DAY,
    MAX_FLEET_CAPACITY_KG,
    MAX_PICKUP_DISTANCE_KM,
)
from order_routing.domain.models import (
    CandidateEvaluation,
    Driver,
    Order,
    ScoreBreakdown,
    TripEstimate,
    Truck,
)


def score_pair(
    order: Order,
    truck: Truck,
    driver: Driver,
    estimate: TripEstimate,
) -> ScoreBreakdown:
    """Compute truck and driver cost components (lower total score is better)."""
    utilization = max(order.weight_kg / truck.capacity_kg, order.volume_m3 / truck.capacity_m3)
    truck_cost = (
        30.0 * (1.0 - utilization)
        + 25.0 * (truck.capacity_kg / MAX_FLEET_CAPACITY_KG)
        + 25.0 * (1.0 if truck.refrigerated and not order.temp_controlled else 0.0)
        + 15.0 * (1.0 if truck.hazmat_approved and not order.hazmat else 0.0)
        + 10.0 * (estimate.depot_to_pickup_km / MAX_PICKUP_DISTANCE_KM)
    )

    rating_weight = 20.0 if order.priority == "express" else 5.0
    driver_cost = (
        rating_weight * (5.0 - driver.rating)
        + 20.0 * (1.0 if driver.hazmat_certified and not order.hazmat else 0.0)
        + 8.0
        * (1.0 if driver.licence_class == "HMV" and truck.gvw_kg <= HMV_GVW_THRESHOLD_KG else 0.0)
        + 8.0 * (driver.hours_driven_today / MAX_DRIVER_HOURS_PER_DAY)
    )

    return ScoreBreakdown(truck_cost=truck_cost, driver_cost=driver_cost)


def candidate_sort_key(evaluation: CandidateEvaluation) -> tuple[float, float, float, str, str]:
    """Deterministic sort key with tie-breaks on truck_cost, driver_cost, and IDs."""
    if evaluation.score_breakdown is None:
        raise ValueError("Cannot sort candidate without a score breakdown")
    breakdown = evaluation.score_breakdown
    return (
        round(breakdown.total, 6),
        round(breakdown.truck_cost, 6),
        round(breakdown.driver_cost, 6),
        evaluation.truck.truck_id,
        evaluation.driver.driver_id,
    )
