"""Routing orchestration service with lock, transactions, retries, and idempotency."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from order_routing.db import repository
from order_routing.db.connection import connect, immediate_tx
from order_routing.domain.batch_order import sort_orders_for_batch
from order_routing.domain.engine import decide
from order_routing.domain.errors import (
    IdempotencyConflictError,
    InvalidStateTransitionError,
    OrderRoutingError,
    OrderUnroutableError,
    ServiceBusyError,
)
from order_routing.domain.models import Driver, RoutedDecision, Truck, UnroutableDecision
from order_routing.domain.order_input import OrderIn

MAX_WRITE_RETRIES = 3


def _serialize_truck(truck: Truck) -> dict[str, Any]:
    return {
        "truck_id": truck.truck_id,
        "type": truck.type,
        "capacity_kg": truck.capacity_kg,
        "capacity_m3": truck.capacity_m3,
        "gvw_kg": truck.gvw_kg,
        "refrigerated": truck.refrigerated,
        "hazmat_approved": truck.hazmat_approved,
    }


def _serialize_driver(driver: Driver) -> dict[str, Any]:
    return {
        "driver_id": driver.driver_id,
        "name": driver.name,
        "licence_class": driver.licence_class,
        "hazmat_certified": driver.hazmat_certified,
        "rating": driver.rating,
        "hours_driven_today": driver.hours_driven_today,
    }


def _format_routed_response(
    *,
    decision: RoutedDecision,
    replayed: bool,
) -> dict[str, Any]:
    return {
        "order_id": decision.order.order_id,
        "status": "ACTIVE",
        "replayed": replayed,
        "depot": decision.depot,
        "truck": _serialize_truck(decision.truck),
        "driver": _serialize_driver(decision.driver),
        "depot_to_pickup_km": round(decision.estimate.depot_to_pickup_km, 2),
        "pickup_to_drop_km": round(decision.estimate.pickup_to_drop_km, 2),
        "total_distance_km": round(decision.estimate.total_distance_km, 2),
        "estimated_hours": round(decision.estimate.estimated_hours, 2),
        "score": round(decision.score, 2),
        "score_breakdown": {
            "truck_cost": round(decision.score_breakdown.truck_cost, 2),
            "driver_cost": round(decision.score_breakdown.driver_cost, 2),
        },
        "valid_pairs_considered": decision.valid_pairs_considered,
        "reason": decision.reason,
    }


def _format_replayed_assignment(
    conn: sqlite3.Connection,
    row: dict[str, Any],
) -> dict[str, Any]:
    truck = repository.get_truck_by_id(conn, row["truck_id"])
    driver = repository.get_driver_by_id(conn, row["driver_id"])
    if truck is None or driver is None:
        raise RuntimeError("Replayed assignment references missing truck or driver")
    d2p = float(row["depot_to_pickup_km"])
    p2d = float(row["pickup_to_drop_km"])
    return {
        "order_id": row["order_id"],
        "status": row["status"],
        "replayed": True,
        "depot": row["depot"],
        "truck": _serialize_truck(truck),
        "driver": _serialize_driver(driver),
        "depot_to_pickup_km": round(d2p, 2),
        "pickup_to_drop_km": round(p2d, 2),
        "total_distance_km": round(d2p + p2d, 2),
        "estimated_hours": round(float(row["estimated_hours"]), 2),
        "score": round(float(row["score"]), 2),
        "score_breakdown": {
            "truck_cost": round(float(row["score_breakdown"]["truck_cost"]), 2),
            "driver_cost": round(float(row["score_breakdown"]["driver_cost"]), 2),
        },
        "valid_pairs_considered": 0,
        "reason": row["reason"],
    }


class RoutingService:
    """Thread-safe, transactionally consistent routing service."""

    def __init__(self, db_path: Path, *, busy_timeout_ms: int = 5000) -> None:
        self._db_path = db_path
        self._busy_timeout_ms = busy_timeout_ms
        self._lock = threading.RLock()

    def _connect(self) -> sqlite3.Connection:
        return connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)

    def route_one(self, order_in: OrderIn) -> dict[str, Any]:
        """Route a single validated order under lock and immediate transaction."""
        with self._lock:
            return self._route_one_locked(order_in)

    def _route_one_locked(self, order_in: OrderIn) -> dict[str, Any]:
        payload_hash = order_in.payload_hash()
        order = order_in.to_domain()
        canonical_json = order_in.canonical_dict()

        for _attempt in range(MAX_WRITE_RETRIES):
            unroutable_decision: UnroutableDecision | None = None
            try:
                with closing(self._connect()) as conn, immediate_tx(conn):
                    existing = repository.get_latest_assignment_for_order(conn, order.order_id)
                    if existing is not None:
                        if existing["status"] == "ACTIVE":
                            if existing["payload_hash"] == payload_hash:
                                return _format_replayed_assignment(conn, existing)
                            raise IdempotencyConflictError(order.order_id)
                        if existing["status"] == "COMPLETED":
                            raise InvalidStateTransitionError(
                                order.order_id,
                                f"Order {order.order_id!r} is already COMPLETED.",
                            )

                    snapshot = repository.load_fleet_snapshot(conn)
                    decision = decide(order, snapshot)
                    now = datetime.now(UTC).isoformat()

                    if isinstance(decision, UnroutableDecision):
                        repository.insert_routing_event(
                            conn,
                            order_id=order.order_id,
                            event_type="ORDER_UNROUTABLE",
                            payload={
                                "blocking_rules": list(decision.blocking_rules),
                                "reasons": list(decision.reasons),
                            },
                            created_at=now,
                        )
                        unroutable_decision = decision
                    else:
                        breakdown_dict = {
                            "truck_cost": round(decision.score_breakdown.truck_cost, 6),
                            "driver_cost": round(decision.score_breakdown.driver_cost, 6),
                        }
                        repository.insert_assignment(
                            conn,
                            order_id=order.order_id,
                            customer=order.customer,
                            payload_hash=payload_hash,
                            order_json=canonical_json,
                            depot=decision.depot,
                            truck_id=decision.truck.truck_id,
                            driver_id=decision.driver.driver_id,
                            depot_to_pickup_km=decision.estimate.depot_to_pickup_km,
                            pickup_to_drop_km=decision.estimate.pickup_to_drop_km,
                            estimated_hours=decision.estimate.estimated_hours,
                            score=decision.score,
                            score_breakdown=breakdown_dict,
                            reason=decision.reason,
                            created_at=now,
                        )
                        repository.insert_routing_event(
                            conn,
                            order_id=order.order_id,
                            event_type="ORDER_ROUTED",
                            payload={
                                "depot": decision.depot,
                                "truck_id": decision.truck.truck_id,
                                "driver_id": decision.driver.driver_id,
                                "score": decision.score,
                            },
                            created_at=now,
                        )
                        return _format_routed_response(decision=decision, replayed=False)

                if unroutable_decision is not None:
                    raise OrderUnroutableError(
                        order.order_id,
                        unroutable_decision.blocking_rules,
                        unroutable_decision.reasons,
                    )
            except (sqlite3.IntegrityError, sqlite3.OperationalError):
                continue

        raise ServiceBusyError()

    def route_batch(self, raw_orders: Sequence[Any]) -> dict[str, Any]:
        """Validate, deduplicate, prioritize, and route a batch of orders under one lock hold."""
        results_by_index: dict[int, dict[str, Any]] = {}
        valid_entries: list[tuple[int, OrderIn]] = []
        seen_order_ids: set[str] = set()

        invalid_count = 0
        duplicate_count = 0

        for idx, raw in enumerate(raw_orders):
            try:
                order_in = raw if isinstance(raw, OrderIn) else OrderIn.model_validate(raw)
            except ValidationError as exc:
                invalid_count += 1
                raw_id = raw.get("order_id") if isinstance(raw, dict) else None
                results_by_index[idx] = {
                    "order_id": raw_id,
                    "outcome": "INVALID",
                    "error": {
                        "code": "VALIDATION_ERROR",
                        "message": "Order failed validation.",
                        "details": {"errors": exc.errors(include_url=False)},
                    },
                }
                continue

            if order_in.order_id in seen_order_ids:
                duplicate_count += 1
                results_by_index[idx] = {
                    "order_id": order_in.order_id,
                    "outcome": "DUPLICATE_IN_BATCH",
                    "error": {
                        "code": "DUPLICATE_IN_BATCH",
                        "message": f"Duplicate order_id {order_in.order_id!r} in batch.",
                    },
                }
                continue

            seen_order_ids.add(order_in.order_id)
            valid_entries.append((idx, order_in))

        domain_to_entry = {entry[1].order_id: entry for entry in valid_entries}
        sorted_domain = sort_orders_for_batch([entry[1].to_domain() for entry in valid_entries])

        routed_count = 0
        unroutable_count = 0
        replayed_count = 0

        with self._lock:
            for domain_order in sorted_domain:
                idx, order_in = domain_to_entry[domain_order.order_id]
                try:
                    routed = self._route_one_locked(order_in)
                    if routed["replayed"]:
                        replayed_count += 1
                        outcome = "REPLAYED"
                    else:
                        routed_count += 1
                        outcome = "ROUTED"
                    results_by_index[idx] = {
                        "order_id": order_in.order_id,
                        "outcome": outcome,
                        "assignment": routed,
                    }
                except OrderRoutingError as exc:
                    unroutable_count += 1
                    results_by_index[idx] = {
                        "order_id": order_in.order_id,
                        "outcome": "UNROUTABLE",
                        "error": {
                            "code": exc.code,
                            "message": exc.message,
                            "details": exc.details,
                        },
                    }

        ordered_results = [results_by_index[i] for i in range(len(raw_orders))]
        return {
            "summary": {
                "total": len(raw_orders),
                "routed": routed_count,
                "unroutable": unroutable_count,
                "invalid": invalid_count,
                "duplicates_in_batch": duplicate_count,
                "replayed": replayed_count,
            },
            "results": ordered_results,
        }
