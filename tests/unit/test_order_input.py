"""Unit tests for the shared OrderIn validation model."""

from __future__ import annotations

import math
from dataclasses import FrozenInstanceError
from typing import Any

import pytest
from pydantic import ValidationError

from order_routing.domain.models import Order
from order_routing.domain.order_input import OrderIn


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "order_id": "O0001",
        "customer": "Acme Corp",
        "pickup_lat": 19.076,
        "pickup_lon": 72.8777,
        "drop_lat": 19.2183,
        "drop_lon": 72.9781,
        "weight_kg": 500.0,
        "volume_m3": 2.5,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard",
    }
    payload.update(overrides)
    return payload


def test_valid_order_in_and_to_domain() -> None:
    order_in = OrderIn(**_valid_payload(priority="express"))
    domain = order_in.to_domain()

    assert isinstance(domain, Order)
    assert domain.order_id == "O0001"
    assert domain.customer == "Acme Corp"
    assert domain.priority == "express"
    assert domain.weight_kg == 500.0
    assert domain.volume_m3 == 2.5

    with pytest.raises(FrozenInstanceError):
        domain.order_id = "O9999"  # type: ignore[misc]


def test_strips_text_fields() -> None:
    order_in = OrderIn(**_valid_payload(order_id="  O0002  ", customer="  Beta Ltd \n"))
    assert order_in.order_id == "O0002"
    assert order_in.customer == "Beta Ltd"


@pytest.mark.parametrize("field_name", ["order_id", "customer"])
@pytest.mark.parametrize("bad_value", ["", "   ", "\t\n", 123, None])
def test_rejects_empty_or_non_string_text_fields(field_name: str, bad_value: Any) -> None:
    with pytest.raises(ValidationError):
        OrderIn(**_valid_payload(**{field_name: bad_value}))


@pytest.mark.parametrize(
    "missing_field",
    [
        "order_id",
        "customer",
        "pickup_lat",
        "pickup_lon",
        "drop_lat",
        "drop_lon",
        "weight_kg",
        "volume_m3",
        "temp_controlled",
        "hazmat",
        "priority",
    ],
)
def test_rejects_missing_required_fields(missing_field: str) -> None:
    payload = _valid_payload()
    del payload[missing_field]
    with pytest.raises(ValidationError):
        OrderIn(**payload)


def test_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        OrderIn(**_valid_payload(unexpected="nope"))


@pytest.mark.parametrize("field_name", ["weight_kg", "volume_m3"])
@pytest.mark.parametrize("bad_value", [0, 0.0, -0.01, -100, math.nan, math.inf, -math.inf, True])
def test_rejects_non_positive_or_non_finite_load(field_name: str, bad_value: Any) -> None:
    with pytest.raises(ValidationError):
        OrderIn(**_valid_payload(**{field_name: bad_value}))


@pytest.mark.parametrize(
    ("field_name", "valid_values", "invalid_values"),
    [
        ("pickup_lat", [-90.0, 0.0, 90.0], [-90.0001, 90.0001, math.nan, math.inf, False]),
        ("drop_lat", [-90.0, 90.0], [-91.0, 91.0, -math.inf, True]),
        ("pickup_lon", [-180.0, 0.0, 180.0], [-180.0001, 180.0001, math.nan, math.inf, True]),
        ("drop_lon", [-180.0, 180.0], [-181.0, 181.0, -math.inf, False]),
    ],
)
def test_coordinate_bounds(
    field_name: str,
    valid_values: list[float],
    invalid_values: list[Any],
) -> None:
    for val in valid_values:
        model = OrderIn(**_valid_payload(**{field_name: val}))
        assert getattr(model, field_name) == val

    for bad in invalid_values:
        with pytest.raises(ValidationError):
            OrderIn(**_valid_payload(**{field_name: bad}))


@pytest.mark.parametrize("field_name", ["temp_controlled", "hazmat"])
@pytest.mark.parametrize("bad_bool", ["true", "false", "True", "1", "0", 1, 0, None])
def test_rejects_non_strict_booleans(field_name: str, bad_bool: Any) -> None:
    with pytest.raises(ValidationError):
        OrderIn(**_valid_payload(**{field_name: bad_bool}))


@pytest.mark.parametrize("bad_priority", ["urgent", "EXPRESS", "Standard", "", None, 1])
def test_rejects_invalid_priority(bad_priority: Any) -> None:
    with pytest.raises(ValidationError):
        OrderIn(**_valid_payload(priority=bad_priority))


def test_payload_hash_is_deterministic_and_canonical() -> None:
    order_a = OrderIn(**_valid_payload(order_id="O0001", weight_kg=500, volume_m3=2))
    order_b = OrderIn(**_valid_payload(order_id=" O0001 ", weight_kg=500.0, volume_m3=2.0))
    order_c = OrderIn(**_valid_payload(weight_kg=500.1))

    hash_a = order_a.payload_hash()
    assert len(hash_a) == 64
    assert hash_a == order_b.payload_hash()
    assert hash_a != order_c.payload_hash()
