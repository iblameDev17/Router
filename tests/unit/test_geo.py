"""Unit tests for geographic distance calculations."""

from __future__ import annotations

import math

import pytest

from order_routing.constants import DEPOTS, EARTH_RADIUS_KM
from order_routing.domain.geo import haversine_km


def test_same_point_returns_zero() -> None:
    lat, lon = DEPOTS["BOM"]
    assert haversine_km(lat, lon, lat, lon) == 0.0


def test_symmetry() -> None:
    del_lat, del_lon = DEPOTS["DEL"]
    blr_lat, blr_lon = DEPOTS["BLR"]
    assert haversine_km(del_lat, del_lon, blr_lat, blr_lon) == pytest.approx(
        haversine_km(blr_lat, blr_lon, del_lat, del_lon),
        rel=1e-12,
    )


def test_one_degree_latitude_matches_earth_radius() -> None:
    expected = EARTH_RADIUS_KM * math.radians(1.0)
    assert haversine_km(0.0, 0.0, 1.0, 0.0) == pytest.approx(expected, rel=1e-12)


def test_known_hyd_to_del_distance() -> None:
    hyd_lat, hyd_lon = DEPOTS["HYD"]
    del_lat, del_lon = DEPOTS["DEL"]
    dist = haversine_km(hyd_lat, hyd_lon, del_lat, del_lon)
    assert 1250.0 < dist < 1265.0


@pytest.mark.parametrize(
    ("p1", "p2"),
    [
        ((0.0, 0.0), (0.0, 180.0)),
        ((90.0, 0.0), (-90.0, 0.0)),
        ((19.0760, 72.8777), (-19.0760, -107.1223)),
    ],
)
def test_antipodal_points_equal_half_circumference(
    p1: tuple[float, float],
    p2: tuple[float, float],
) -> None:
    expected = math.pi * EARTH_RADIUS_KM
    assert haversine_km(p1[0], p1[1], p2[0], p2[1]) == pytest.approx(expected, rel=1e-12)
