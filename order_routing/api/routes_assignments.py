"""Assignment lifecycle endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from order_routing.api.deps import get_assignment_service
from order_routing.services.assignment_service import AssignmentService

router = APIRouter(prefix="/assignments", tags=["assignments"])

AssignmentStatus = Literal["ACTIVE", "CANCELLED", "COMPLETED"]


@router.get("")
def list_assignments(
    status: AssignmentStatus | None = Query(default=None),
    assignments: AssignmentService = Depends(get_assignment_service),
) -> list[dict[str, Any]]:
    """List assignments, optionally filtered by status."""
    return assignments.list(status=status)


@router.get("/{order_id}")
def get_assignment(
    order_id: str,
    assignments: AssignmentService = Depends(get_assignment_service),
) -> dict[str, Any]:
    """Get the latest assignment for an order_id."""
    return assignments.get(order_id)


@router.delete("/{order_id}")
def cancel_assignment(
    order_id: str,
    assignments: AssignmentService = Depends(get_assignment_service),
) -> dict[str, Any]:
    """Cancel an ACTIVE assignment (idempotent if already CANCELLED)."""
    return assignments.cancel(order_id)


@router.post("/{order_id}/complete")
def complete_assignment(
    order_id: str,
    assignments: AssignmentService = Depends(get_assignment_service),
) -> dict[str, Any]:
    """Complete an ACTIVE assignment and credit driver hours (idempotent if COMPLETED)."""
    return assignments.complete(order_id)
