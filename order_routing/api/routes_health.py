"""Health and data-quality endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from order_routing.api.deps import get_fleet_service
from order_routing.api.schemas import HealthResponse
from order_routing.domain.errors import OrderRoutingError
from order_routing.services.fleet_service import FleetService

router = APIRouter(tags=["observability"])


@router.get("/health", response_model=HealthResponse)
def health(fleet: FleetService = Depends(get_fleet_service)) -> dict[str, Any]:
    """Check database connectivity and report fleet/assignment counts."""
    try:
        return fleet.health()
    except Exception as exc:
        raise OrderRoutingError(
            status_code=503,
            code="HEALTH_CHECK_FAILED",
            message="Database health check failed.",
        ) from exc


@router.get("/data-quality")
def data_quality(fleet: FleetService = Depends(get_fleet_service)) -> dict[str, Any]:
    """Return data-quality summary and quarantined/exclusion findings."""
    return fleet.get_data_quality()
