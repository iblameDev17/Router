"""Order routing endpoints (single and batch)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status

from order_routing.api.deps import get_routing_service, get_settings
from order_routing.api.schemas import BatchRouteRequest
from order_routing.config import Settings
from order_routing.domain.errors import BadRequestError
from order_routing.domain.order_input import OrderIn
from order_routing.services.routing_service import RoutingService

router = APIRouter(prefix="/orders", tags=["routing"])


@router.post("/route", status_code=status.HTTP_201_CREATED)
def route_order(
    order: OrderIn,
    response: Response,
    routing: RoutingService = Depends(get_routing_service),
) -> dict[str, Any]:
    """Route a single order, returning 201 on new assignment or 200 on idempotent replay."""
    result = routing.route_one(order)
    response.status_code = status.HTTP_200_OK if result["replayed"] else status.HTTP_201_CREATED
    return result


@router.post("/route-batch")
def route_batch(
    body: BatchRouteRequest,
    settings: Settings = Depends(get_settings),
    routing: RoutingService = Depends(get_routing_service),
) -> dict[str, Any]:
    """Validate, deduplicate, prioritize, and route a batch of orders."""
    if len(body.orders) > settings.max_batch_size:
        raise BadRequestError(
            f"Batch size {len(body.orders)} exceeds max_batch_size ({settings.max_batch_size}).",
            details={"max_batch_size": settings.max_batch_size, "received": len(body.orders)},
        )
    return routing.route_batch(body.orders)
