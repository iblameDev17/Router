"""Fleet inspection endpoints for drivers and trucks."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from order_routing.api.deps import get_fleet_service
from order_routing.services.fleet_service import FleetService

router = APIRouter(tags=["fleet"])

DepotCode = Literal["DEL", "BOM", "BLR", "HYD"]


@router.get("/drivers")
def list_drivers(
    available_only: bool = Query(default=False),
    depot: DepotCode | None = Query(default=None),
    fleet: FleetService = Depends(get_fleet_service),
) -> list[dict[str, Any]]:
    """List drivers with live assignment and availability status."""
    return fleet.list_drivers(depot=depot, available_only=available_only)


@router.get("/trucks")
def list_trucks(
    available_only: bool = Query(default=False),
    depot: DepotCode | None = Query(default=None),
    fleet: FleetService = Depends(get_fleet_service),
) -> list[dict[str, Any]]:
    """List trucks with live assignment and availability status."""
    return fleet.list_trucks(depot=depot, available_only=available_only)
