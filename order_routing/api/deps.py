"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Request

from order_routing.config import Settings
from order_routing.services.assignment_service import AssignmentService
from order_routing.services.fleet_service import FleetService
from order_routing.services.routing_service import RoutingService


def get_settings(request: Request) -> Settings:
    """Return application Settings from app state."""
    return request.app.state.settings  # type: ignore[no-any-return]


def get_routing_service(request: Request) -> RoutingService:
    """Return RoutingService from app state."""
    return request.app.state.routing_service  # type: ignore[no-any-return]


def get_assignment_service(request: Request) -> AssignmentService:
    """Return AssignmentService from app state."""
    return request.app.state.assignment_service  # type: ignore[no-any-return]


def get_fleet_service(request: Request) -> FleetService:
    """Return FleetService from app state."""
    return request.app.state.fleet_service  # type: ignore[no-any-return]
