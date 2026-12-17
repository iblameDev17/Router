"""Pure hard routing rules (R1-R8) and trip estimation."""

from __future__ import annotations

from collections.abc import Callable

from order_routing.constants import (
    AVERAGE_SPEED_KMPH,
    DEPOTS,
    HANDLING_HOURS,
    HMV_GVW_THRESHOLD_KG,
    MAX_DRIVER_HOURS_PER_DAY,
    MAX_PICKUP_DISTANCE_KM,
)
from order_routing.domain.geo import haversine_km
from order_routing.domain.models import (
    Depot,
    Driver,
    FleetSnapshot,
    Order,
    RuleResult,
    TripEstimate,
    Truck,
)

DEPOT_MAP: dict[str, Depot] = {
    code: Depot(code=code, lat=lat, lon=lon) for code, (lat, lon) in DEPOTS.items()
}


def estimate_trip(depot: Depot, order: Order) -> TripEstimate:
    """Compute haversine leg distances and estimated trip hours."""
    depot_to_pickup = haversine_km(depot.lat, depot.lon, order.pickup_lat, order.pickup_lon)
    pickup_to_drop = haversine_km(
        order.pickup_lat, order.pickup_lon, order.drop_lat, order.drop_lon
    )
    total_km = depot_to_pickup + pickup_to_drop
    hours = total_km / AVERAGE_SPEED_KMPH + HANDLING_HOURS
    return TripEstimate(
        depot_to_pickup_km=depot_to_pickup,
        pickup_to_drop_km=pickup_to_drop,
        total_distance_km=total_km,
        estimated_hours=hours,
    )


def check_r1_availability(
    _order: Order,
    truck: Truck,
    driver: Driver,
    snapshot: FleetSnapshot,
    _estimate: TripEstimate,
) -> RuleResult:
    """R1: Both truck and driver must be active/on-duty and unassigned."""
    if (
        truck.status == "available"
        and driver.on_duty
        and truck.truck_id not in snapshot.busy_truck_ids
        and driver.driver_id not in snapshot.busy_driver_ids
    ):
        return RuleResult(code="R1", passed=True)
    return RuleResult(code="R1", passed=False, reason="Truck or driver is unavailable or busy.")


def check_r2_capacity(
    order: Order,
    truck: Truck,
    _driver: Driver,
    _snapshot: FleetSnapshot,
    _estimate: TripEstimate,
) -> RuleResult:
    """R2: Truck weight and volume capacities must meet or exceed the order."""
    if truck.capacity_kg >= order.weight_kg and truck.capacity_m3 >= order.volume_m3:
        return RuleResult(code="R2", passed=True)
    return RuleResult(code="R2", passed=False, reason="Order exceeds truck weight or volume.")


def check_r3_refrigeration(
    order: Order,
    truck: Truck,
    _driver: Driver,
    _snapshot: FleetSnapshot,
    _estimate: TripEstimate,
) -> RuleResult:
    """R3: Temperature-controlled orders require a refrigerated truck."""
    if not order.temp_controlled or truck.refrigerated:
        return RuleResult(code="R3", passed=True)
    return RuleResult(code="R3", passed=False, reason="Order requires a refrigerated truck.")


def check_r4_hazmat(
    order: Order,
    truck: Truck,
    driver: Driver,
    _snapshot: FleetSnapshot,
    _estimate: TripEstimate,
) -> RuleResult:
    """R4: Hazmat orders require both a hazmat-approved truck and certified driver."""
    if not order.hazmat or (truck.hazmat_approved and driver.hazmat_certified):
        return RuleResult(code="R4", passed=True)
    return RuleResult(code="R4", passed=False, reason="Order requires hazmat truck and driver.")


def check_r5_licence_class(
    _order: Order,
    truck: Truck,
    driver: Driver,
    _snapshot: FleetSnapshot,
    _estimate: TripEstimate,
) -> RuleResult:
    """R5: Trucks with GVW > 7500 kg require an HMV-licensed driver."""
    if truck.gvw_kg <= HMV_GVW_THRESHOLD_KG or driver.licence_class == "HMV":
        return RuleResult(code="R5", passed=True)
    return RuleResult(code="R5", passed=False, reason="Truck GVW > 7500 kg requires HMV licence.")


def check_r6_same_depot(
    _order: Order,
    truck: Truck,
    driver: Driver,
    _snapshot: FleetSnapshot,
    _estimate: TripEstimate,
) -> RuleResult:
    """R6: Truck and driver must belong to the same home depot."""
    if truck.depot == driver.depot:
        return RuleResult(code="R6", passed=True)
    return RuleResult(code="R6", passed=False, reason="Truck and driver are at different depots.")


def check_r7_driving_hours(
    _order: Order,
    _truck: Truck,
    driver: Driver,
    _snapshot: FleetSnapshot,
    estimate: TripEstimate,
) -> RuleResult:
    """R7: Driver's daily hours plus trip duration must not exceed 9.0 hours."""
    if driver.hours_driven_today + estimate.estimated_hours <= MAX_DRIVER_HOURS_PER_DAY:
        return RuleResult(code="R7", passed=True)
    return RuleResult(code="R7", passed=False, reason="Trip exceeds driver 9.0h daily limit.")


def check_r8_pickup_radius(
    _order: Order,
    _truck: Truck,
    _driver: Driver,
    _snapshot: FleetSnapshot,
    estimate: TripEstimate,
) -> RuleResult:
    """R8: Depot-to-pickup straight-line distance must be <= 100.0 km."""
    if estimate.depot_to_pickup_km <= MAX_PICKUP_DISTANCE_KM:
        return RuleResult(code="R8", passed=True)
    return RuleResult(code="R8", passed=False, reason="Pickup is more than 100 km from depot.")


RuleFn = Callable[[Order, Truck, Driver, FleetSnapshot, TripEstimate], RuleResult]

RULES: dict[str, RuleFn] = {
    "R1": check_r1_availability,
    "R2": check_r2_capacity,
    "R3": check_r3_refrigeration,
    "R4": check_r4_hazmat,
    "R5": check_r5_licence_class,
    "R6": check_r6_same_depot,
    "R7": check_r7_driving_hours,
    "R8": check_r8_pickup_radius,
}


def evaluate_rules(
    order: Order,
    truck: Truck,
    driver: Driver,
    snapshot: FleetSnapshot,
    estimate: TripEstimate,
) -> tuple[RuleResult, ...]:
    """Evaluate all registered routing rules for a candidate pair."""
    return tuple(rule(order, truck, driver, snapshot, estimate) for rule in RULES.values())
