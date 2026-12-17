"""Assignment lifecycle service (get, list, cancel, complete)."""

from __future__ import annotations

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from order_routing.db import repository
from order_routing.db.connection import connect, immediate_tx
from order_routing.domain.errors import AssignmentNotFoundError, InvalidStateTransitionError


class AssignmentService:
    """Manages persisted assignment reads and lifecycle transitions."""

    def __init__(self, db_path: Path, *, busy_timeout_ms: int = 5000) -> None:
        self._db_path = db_path
        self._busy_timeout_ms = busy_timeout_ms

    def get(self, order_id: str) -> dict[str, Any]:
        """Return the latest assignment for order_id or raise AssignmentNotFoundError."""
        with closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn:
            row = repository.get_latest_assignment_for_order(conn, order_id)
        if row is None:
            raise AssignmentNotFoundError(order_id)
        return row

    def list(self, *, status: str | None = None) -> list[dict[str, Any]]:
        """List assignments optionally filtered by status."""
        with closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn:
            return repository.list_assignments(conn, status=status)

    def cancel(self, order_id: str) -> dict[str, Any]:
        """Transition ACTIVE -> CANCELLED (idempotent if already CANCELLED)."""
        with (
            closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn,
            immediate_tx(conn),
        ):
            existing = repository.get_latest_assignment_for_order(conn, order_id)
            if existing is None:
                raise AssignmentNotFoundError(order_id)
            if existing["status"] == "CANCELLED":
                return existing
            if existing["status"] == "COMPLETED":
                raise InvalidStateTransitionError(
                    order_id,
                    f"Cannot cancel assignment for {order_id!r} because it is COMPLETED.",
                )

            now = datetime.now(UTC).isoformat()
            repository.update_assignment_status(conn, existing["assignment_id"], "CANCELLED", now)
            repository.insert_routing_event(
                conn,
                order_id=order_id,
                event_type="ASSIGNMENT_CANCELLED",
                payload={"assignment_id": existing["assignment_id"]},
                created_at=now,
            )
            updated = repository.get_latest_assignment_for_order(conn, order_id)
            if updated is None:
                raise AssignmentNotFoundError(order_id)
            return updated

    def complete(self, order_id: str) -> dict[str, Any]:
        """Transition ACTIVE -> COMPLETED and credit driver hours (idempotent if COMPLETED)."""
        with (
            closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn,
            immediate_tx(conn),
        ):
            existing = repository.get_latest_assignment_for_order(conn, order_id)
            if existing is None:
                raise AssignmentNotFoundError(order_id)
            if existing["status"] == "COMPLETED":
                driver = repository.get_driver_by_id(conn, existing["driver_id"])
                if driver is None:
                    raise RuntimeError(f"Driver {existing['driver_id']!r} not found")
                return {**existing, "driver_hours_driven_today": driver.hours_driven_today}
            if existing["status"] == "CANCELLED":
                raise InvalidStateTransitionError(
                    order_id,
                    f"Cannot complete assignment for {order_id!r} because it is CANCELLED.",
                )

            now = datetime.now(UTC).isoformat()
            repository.update_assignment_status(conn, existing["assignment_id"], "COMPLETED", now)
            new_hours = repository.add_driver_hours(
                conn,
                existing["driver_id"],
                float(existing["estimated_hours"]),
            )
            repository.insert_routing_event(
                conn,
                order_id=order_id,
                event_type="ASSIGNMENT_COMPLETED",
                payload={
                    "assignment_id": existing["assignment_id"],
                    "driver_id": existing["driver_id"],
                    "hours_added": existing["estimated_hours"],
                    "new_hours_driven_today": new_hours,
                },
                created_at=now,
            )
            updated = repository.get_latest_assignment_for_order(conn, order_id)
            if updated is None:
                raise AssignmentNotFoundError(order_id)
            return {**updated, "driver_hours_driven_today": round(new_hours, 4)}
