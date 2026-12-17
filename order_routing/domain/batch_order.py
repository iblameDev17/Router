"""Deterministic ordering for batch routing."""

from __future__ import annotations

from collections.abc import Sequence

from order_routing.constants import MAX_FLEET_CAPACITY_KG, MAX_FLEET_CAPACITY_M3
from order_routing.domain.models import Order


def order_sort_key(order: Order) -> tuple[int, int, float, str]:
    """Sort key: express first, special equipment desc, payload fraction desc, order_id asc."""
    priority_rank = 0 if order.priority == "express" else 1
    special_count = int(order.temp_controlled) + int(order.hazmat)
    payload_fraction = max(
        order.weight_kg / MAX_FLEET_CAPACITY_KG,
        order.volume_m3 / MAX_FLEET_CAPACITY_M3,
    )
    return (priority_rank, -special_count, -payload_fraction, order.order_id)


def sort_orders_for_batch(orders: Sequence[Order]) -> list[Order]:
    """Return orders sorted according to batch priority rules."""
    return sorted(orders, key=order_sort_key)
