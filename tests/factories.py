"""Shared test object factories."""

from __future__ import annotations

from order_routing.constants import DEPOTS
from order_routing.domain.models import Driver, FleetSnapshot, Order, TripEstimate, Truck


def make_truck(
    truck_id: str = "T001",
    *,
    type: str = "14ft",
    capacity_kg: float = 4000.0,
    capacity_m3: float = 22.0,
    gvw_kg: int = 7000,
    refrigerated: bool = False,
    hazmat_approved: bool = False,
    depot: str = "BOM",
    status: str = "available",
) -> Truck:
    """Create a Truck instance with sensible defaults."""
    return Truck(
        truck_id=truck_id,
        type=type,
        capacity_kg=capacity_kg,
        capacity_m3=capacity_m3,
        gvw_kg=gvw_kg,
        refrigerated=refrigerated,
        hazmat_approved=hazmat_approved,
        depot=depot,
        status=status,
    )


def make_driver(
    driver_id: str = "D001",
    *,
    name: str = "Test Driver",
    licence_class: str = "LMV",
    hazmat_certified: bool = False,
    depot: str = "BOM",
    hours_driven_today: float = 0.0,
    on_duty: bool = True,
    rating: float = 4.5,
) -> Driver:
    """Create a Driver instance with sensible defaults."""
    return Driver(
        driver_id=driver_id,
        name=name,
        licence_class=licence_class,
        hazmat_certified=hazmat_certified,
        depot=depot,
        hours_driven_today=hours_driven_today,
        on_duty=on_duty,
        rating=rating,
    )


def make_order(
    order_id: str = "O0001",
    *,
    customer: str = "Customer A",
    pickup_lat: float | None = None,
    pickup_lon: float | None = None,
    drop_lat: float | None = None,
    drop_lon: float | None = None,
    weight_kg: float = 1000.0,
    volume_m3: float = 5.0,
    temp_controlled: bool = False,
    hazmat: bool = False,
    priority: str = "standard",
) -> Order:
    """Create an Order instance near BOM by default."""
    bom_lat, bom_lon = DEPOTS["BOM"]
    return Order(
        order_id=order_id,
        customer=customer,
        pickup_lat=bom_lat if pickup_lat is None else pickup_lat,
        pickup_lon=bom_lon if pickup_lon is None else pickup_lon,
        drop_lat=bom_lat + 0.1 if drop_lat is None else drop_lat,
        drop_lon=bom_lon + 0.1 if drop_lon is None else drop_lon,
        weight_kg=weight_kg,
        volume_m3=volume_m3,
        temp_controlled=temp_controlled,
        hazmat=hazmat,
        priority=priority,
    )


def make_snapshot(
    trucks: tuple[Truck, ...] = (),
    drivers: tuple[Driver, ...] = (),
    *,
    busy_truck_ids: frozenset[str] = frozenset(),
    busy_driver_ids: frozenset[str] = frozenset(),
) -> FleetSnapshot:
    """Create a FleetSnapshot."""
    return FleetSnapshot(
        trucks=trucks,
        drivers=drivers,
        busy_truck_ids=busy_truck_ids,
        busy_driver_ids=busy_driver_ids,
    )


def make_estimate(
    *,
    depot_to_pickup_km: float = 10.0,
    pickup_to_drop_km: float = 30.0,
    estimated_hours: float = 1.5,
) -> TripEstimate:
    """Create a TripEstimate."""
    return TripEstimate(
        depot_to_pickup_km=depot_to_pickup_km,
        pickup_to_drop_km=pickup_to_drop_km,
        total_distance_km=depot_to_pickup_km + pickup_to_drop_km,
        estimated_hours=estimated_hours,
    )
