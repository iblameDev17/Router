"""Core pure routing decision engine."""

from __future__ import annotations

from order_routing.domain.explain import explain_unroutable, format_routed_reason
from order_routing.domain.models import (
    CandidateEvaluation,
    FleetSnapshot,
    Order,
    RoutedDecision,
    UnroutableDecision,
)
from order_routing.domain.rules import DEPOT_MAP, estimate_trip, evaluate_rules
from order_routing.domain.scoring import candidate_sort_key, score_pair


def decide(order: Order, snapshot: FleetSnapshot) -> RoutedDecision | UnroutableDecision:
    """Select the lowest-score valid (truck, driver) pair or explain why none qualify."""
    depot_estimates = {code: estimate_trip(depot, order) for code, depot in DEPOT_MAP.items()}

    valid_candidates: list[CandidateEvaluation] = []
    for truck in snapshot.trucks:
        estimate = depot_estimates[truck.depot]
        for driver in snapshot.drivers:
            rule_results = evaluate_rules(order, truck, driver, snapshot, estimate)
            if all(result.passed for result in rule_results):
                breakdown = score_pair(order, truck, driver, estimate)
                valid_candidates.append(
                    CandidateEvaluation(
                        truck=truck,
                        driver=driver,
                        estimate=estimate,
                        rule_results=rule_results,
                        score_breakdown=breakdown,
                    )
                )

    if not valid_candidates:
        return explain_unroutable(order, snapshot, depot_estimates)

    best = min(valid_candidates, key=candidate_sort_key)
    if best.score_breakdown is None:
        raise RuntimeError("Valid candidate missing score breakdown")
    return RoutedDecision(
        order=order,
        depot=best.truck.depot,
        truck=best.truck,
        driver=best.driver,
        estimate=best.estimate,
        score=round(best.score_breakdown.total, 6),
        score_breakdown=best.score_breakdown,
        valid_pairs_considered=len(valid_candidates),
        reason=format_routed_reason(
            best.truck,
            best.driver,
            len(valid_candidates),
            best.score_breakdown,
        ),
    )
