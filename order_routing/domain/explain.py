"""Human-readable explanations for routed and unroutable decisions."""

from __future__ import annotations

from order_routing.constants import (
    HMV_GVW_THRESHOLD_KG,
    MAX_DRIVER_HOURS_PER_DAY,
    MAX_FLEET_CAPACITY_KG,
    MAX_FLEET_CAPACITY_M3,
    MAX_PICKUP_DISTANCE_KM,
)
from order_routing.domain.models import (
    Driver,
    FleetSnapshot,
    Order,
    ScoreBreakdown,
    TripEstimate,
    Truck,
    UnroutableDecision,
)


def format_routed_reason(
    truck: Truck,
    driver: Driver,
    valid_pairs_considered: int,
    breakdown: ScoreBreakdown,
) -> str:
    """Build deterministic explanation text for a routed order."""
    return (
        f"Selected {truck.truck_id} ({truck.type}, {truck.depot}) + "
        f"{driver.driver_id} ({driver.licence_class}, rating {driver.rating:.1f}) "
        f"as the lowest-cost pair out of {valid_pairs_considered} valid options "
        f"(score {breakdown.total:.2f}: truck {breakdown.truck_cost:.2f} + "
        f"driver {breakdown.driver_cost:.2f})."
    )


def explain_unroutable(
    order: Order,
    snapshot: FleetSnapshot,
    depot_estimates: dict[str, TripEstimate],
) -> UnroutableDecision:
    """Diagnose blocking rules and plain-English reasons via the explanation funnel."""
    in_range_depots = {
        code
        for code, estimate in depot_estimates.items()
        if estimate.depot_to_pickup_km <= MAX_PICKUP_DISTANCE_KM
    }
    if not in_range_depots:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R8",),
            reasons=(f"No depot is within {MAX_PICKUP_DISTANCE_KM:.0f} km of pickup.",),
        )

    trucks_in_range = [t for t in snapshot.trucks if t.depot in in_range_depots]
    fitting_trucks = [
        t
        for t in trucks_in_range
        if t.capacity_kg >= order.weight_kg and t.capacity_m3 >= order.volume_m3
    ]
    if not fitting_trucks:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R2",),
            reasons=(
                f"No truck in range can carry {order.weight_kg} kg and {order.volume_m3} m3 "
                f"(max fleet: {MAX_FLEET_CAPACITY_KG:.0f} kg, {MAX_FLEET_CAPACITY_M3} m3).",
            ),
        )

    available_trucks = [
        t
        for t in trucks_in_range
        if t.status == "available" and t.truck_id not in snapshot.busy_truck_ids
    ]
    if not available_trucks:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R1",),
            reasons=("No truck at in-range depots is available and unassigned.",),
        )

    surviving_trucks = [
        t
        for t in available_trucks
        if t.capacity_kg >= order.weight_kg and t.capacity_m3 >= order.volume_m3
    ]
    if not surviving_trucks:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R1", "R2"),
            reasons=(
                f"{len(available_trucks)} available truck(s) in range, but none can carry "
                f"{order.weight_kg} kg and {order.volume_m3} m3.",
            ),
        )

    if order.temp_controlled:
        surviving_trucks = [t for t in surviving_trucks if t.refrigerated]
        if not surviving_trucks:
            return UnroutableDecision(
                order=order,
                blocking_rules=("R3",),
                reasons=("No available, fitting truck in range is refrigerated.",),
            )

    if order.hazmat:
        surviving_trucks = [t for t in surviving_trucks if t.hazmat_approved]
        if not surviving_trucks:
            return UnroutableDecision(
                order=order,
                blocking_rules=("R4",),
                reasons=("No available, fitting truck in range is hazmat-approved.",),
            )

    surviving_depots = {t.depot for t in surviving_trucks}
    surviving_drivers = [
        d
        for d in snapshot.drivers
        if d.depot in surviving_depots and d.on_duty and d.driver_id not in snapshot.busy_driver_ids
    ]
    if not surviving_drivers:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R1",),
            reasons=("No on-duty, unassigned driver is available at the surviving depot(s).",),
        )

    if order.hazmat:
        surviving_drivers = [d for d in surviving_drivers if d.hazmat_certified]
        if not surviving_drivers:
            return UnroutableDecision(
                order=order,
                blocking_rules=("R4",),
                reasons=("No available driver at the surviving depot(s) is hazmat-certified.",),
            )

    hmv_drivers = [d for d in surviving_drivers if d.licence_class == "HMV"]
    if all(t.gvw_kg > HMV_GVW_THRESHOLD_KG for t in surviving_trucks) and not hmv_drivers:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R5",),
            reasons=("All surviving trucks have GVW > 7500 kg and no available driver holds HMV.",),
        )

    hours_ok_drivers = [
        d
        for d in surviving_drivers
        if d.hours_driven_today + depot_estimates[d.depot].estimated_hours
        <= MAX_DRIVER_HOURS_PER_DAY
    ]
    if not hours_ok_drivers:
        return UnroutableDecision(
            order=order,
            blocking_rules=("R7",),
            reasons=(
                "No available driver can complete the trip within "
                f"{MAX_DRIVER_HOURS_PER_DAY:.1f} h.",
            ),
        )

    return UnroutableDecision(
        order=order,
        blocking_rules=("R5", "R7"),
        reasons=(
            f"Of {len(surviving_drivers)} available driver(s), {len(hmv_drivers)} hold HMV and "
            f"{len(hours_ok_drivers)} have remaining hours, but none satisfy both for the "
            "surviving truck(s).",
        ),
    )
