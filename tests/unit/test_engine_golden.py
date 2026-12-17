"""Golden-scenario tests for the pure routing engine."""

from __future__ import annotations

import pytest

from order_routing.constants import DEPOTS
from order_routing.domain.engine import decide
from order_routing.domain.models import RoutedDecision, UnroutableDecision
from tests.factories import make_driver, make_order, make_snapshot, make_truck


@pytest.mark.golden
def test_golden_trap_scenarios() -> None:
    del_lat, del_lon = DEPOTS["DEL"]
    bom_lat, bom_lon = DEPOTS["BOM"]
    hyd_lat, hyd_lon = DEPOTS["HYD"]

    fleet = make_snapshot(
        trucks=(
            make_truck(
                "T006", type="20ft", capacity_kg=7000.0, capacity_m3=38.0, gvw_kg=16000, depot="DEL"
            ),
            make_truck(
                "T016",
                type="reefer_hv",
                capacity_kg=5000.0,
                capacity_m3=28.0,
                gvw_kg=12000,
                refrigerated=True,
                hazmat_approved=True,
                depot="BOM",
            ),
            make_truck("T030", type="14ft", capacity_kg=4000.0, capacity_m3=22.0, depot="HYD"),
        ),
        drivers=(
            make_driver("D021", licence_class="HMV", depot="DEL", rating=4.3),
            make_driver(
                "D022", licence_class="LMV", hazmat_certified=False, depot="BOM", rating=4.8
            ),
            make_driver("D030", licence_class="LMV", depot="HYD", rating=4.5),
        ),
    )

    # Exceeds max fleet volume (38.0 m3) -> R2
    o20 = decide(
        make_order(
            "O0020", pickup_lat=del_lat, pickup_lon=del_lon, weight_kg=6100.0, volume_m3=39.7
        ),
        fleet,
    )
    assert isinstance(o20, UnroutableDecision)
    assert o20.blocking_rules == ("R2",)

    # Exceeds max fleet weight (7000 kg) -> R2
    o26 = decide(
        make_order(
            "O0026", pickup_lat=del_lat, pickup_lon=del_lon, weight_kg=9000.0, volume_m3=30.0
        ),
        fleet,
    )
    assert isinstance(o26, UnroutableDecision)
    assert o26.blocking_rules == ("R2",)

    # BOM hazmat order with 0 hazmat drivers -> R4
    o27 = decide(
        make_order(
            "O0027",
            pickup_lat=bom_lat,
            pickup_lon=bom_lon,
            weight_kg=500.0,
            volume_m3=2.0,
            temp_controlled=True,
            hazmat=True,
            priority="express",
        ),
        fleet,
    )
    assert isinstance(o27, UnroutableDecision)
    assert o27.blocking_rules == ("R4",)

    # HYD -> DEL (~31.88 h) exceeds 9.0 h -> R7
    o29 = decide(
        make_order(
            "O0029",
            pickup_lat=hyd_lat,
            pickup_lon=hyd_lon,
            drop_lat=del_lat,
            drop_lon=del_lon,
            weight_kg=300.0,
            volume_m3=1.5,
        ),
        fleet,
    )
    assert isinstance(o29, UnroutableDecision)
    assert o29.blocking_rules == ("R7",)

    # Valid DEL heavy order routes to T006 + D021
    o19 = decide(
        make_order(
            "O0019",
            pickup_lat=del_lat,
            pickup_lon=del_lon,
            drop_lat=del_lat + 0.2,
            drop_lon=del_lon + 0.2,
            weight_kg=6000.0,
            volume_m3=30.0,
        ),
        fleet,
    )
    assert isinstance(o19, RoutedDecision)
    assert o19.truck.truck_id == "T006"
    assert o19.driver.driver_id == "D021"
