"""Pure domain models for order routing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Depot:
    """Distribution depot location."""

    code: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Truck:
    """Fleet vehicle available for routing."""

    truck_id: str
    type: str
    capacity_kg: float
    capacity_m3: float
    gvw_kg: int
    refrigerated: bool
    hazmat_approved: bool
    depot: str
    status: str


@dataclass(frozen=True)
class Driver:
    """Fleet driver available for routing."""

    driver_id: str
    name: str
    licence_class: str
    hazmat_certified: bool
    depot: str
    hours_driven_today: float
    on_duty: bool
    rating: float


@dataclass(frozen=True)
class Order:
    """Validated delivery order."""

    order_id: str
    customer: str
    pickup_lat: float
    pickup_lon: float
    drop_lat: float
    drop_lon: float
    weight_kg: float
    volume_m3: float
    temp_controlled: bool
    hazmat: bool
    priority: str


@dataclass(frozen=True)
class FleetSnapshot:
    """Immutable view of fleet resources and active reservations."""

    trucks: tuple[Truck, ...]
    drivers: tuple[Driver, ...]
    busy_truck_ids: frozenset[str] = field(default_factory=frozenset)
    busy_driver_ids: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class TripEstimate:
    """Distance and duration estimate for a depot -> pickup -> drop trip."""

    depot_to_pickup_km: float
    pickup_to_drop_km: float
    total_distance_km: float
    estimated_hours: float


@dataclass(frozen=True)
class RuleResult:
    """Outcome of a single hard routing rule evaluation."""

    code: str
    passed: bool
    reason: str = ""


@dataclass(frozen=True)
class ScoreBreakdown:
    """Component costs for a valid truck and driver pair."""

    truck_cost: float
    driver_cost: float

    @property
    def total(self) -> float:
        """Combined routing cost (lower is better)."""
        return self.truck_cost + self.driver_cost


@dataclass(frozen=True)
class CandidateEvaluation:
    """Full rule and score evaluation for a candidate truck and driver pair."""

    truck: Truck
    driver: Driver
    estimate: TripEstimate
    rule_results: tuple[RuleResult, ...]
    score_breakdown: ScoreBreakdown | None = None

    @property
    def passed(self) -> bool:
        """Whether every hard routing rule passed."""
        return all(result.passed for result in self.rule_results)


@dataclass(frozen=True)
class RoutedDecision:
    """Successful routing decision selecting the best valid truck and driver."""

    order: Order
    depot: str
    truck: Truck
    driver: Driver
    estimate: TripEstimate
    score: float
    score_breakdown: ScoreBreakdown
    valid_pairs_considered: int
    reason: str


@dataclass(frozen=True)
class UnroutableDecision:
    """Unsuccessful routing decision detailing blocking rules and causes."""

    order: Order
    blocking_rules: tuple[str, ...]
    reasons: tuple[str, ...]
