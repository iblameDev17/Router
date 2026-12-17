"""Unit tests for Settings configuration and domain model helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from order_routing.config import Settings
from order_routing.domain.models import (
    CandidateEvaluation,
    Driver,
    RuleResult,
    ScoreBreakdown,
    TripEstimate,
    Truck,
)


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "ORDER_ROUTING_DB_PATH",
        "ORDER_ROUTING_DATA_DIR",
        "ORDER_ROUTING_RESEED",
        "ORDER_ROUTING_MAX_BATCH_SIZE",
        "ORDER_ROUTING_BUSY_TIMEOUT_MS",
        "ORDER_ROUTING_LOG_LEVEL",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings.from_env()
    assert settings.db_path == Path("var/routing.db")
    assert settings.data_dir == Path("data")
    assert settings.reseed is False
    assert settings.max_batch_size == 100
    assert settings.busy_timeout_ms == 5000
    assert settings.log_level == "INFO"


def test_settings_from_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORDER_ROUTING_DB_PATH", "tmp/custom.db")
    monkeypatch.setenv("ORDER_ROUTING_DATA_DIR", "custom_data")
    monkeypatch.setenv("ORDER_ROUTING_RESEED", "true")
    monkeypatch.setenv("ORDER_ROUTING_MAX_BATCH_SIZE", "25")
    monkeypatch.setenv("ORDER_ROUTING_BUSY_TIMEOUT_MS", "2500")
    monkeypatch.setenv("ORDER_ROUTING_LOG_LEVEL", "debug")

    settings = Settings.from_env()
    assert settings.db_path == Path("tmp/custom.db")
    assert settings.data_dir == Path("custom_data")
    assert settings.reseed is True
    assert settings.max_batch_size == 25
    assert settings.busy_timeout_ms == 2500
    assert settings.log_level == "DEBUG"


def test_score_breakdown_total_and_candidate_passed() -> None:
    breakdown = ScoreBreakdown(truck_cost=12.5, driver_cost=3.25)
    assert breakdown.total == 15.75

    truck = Truck(
        truck_id="T001",
        type="14ft",
        capacity_kg=4000.0,
        capacity_m3=22.0,
        gvw_kg=7000,
        refrigerated=False,
        hazmat_approved=False,
        depot="BOM",
        status="available",
    )
    driver = Driver(
        driver_id="D001",
        name="Test Driver",
        licence_class="LMV",
        hazmat_certified=False,
        depot="BOM",
        hours_driven_today=1.0,
        on_duty=True,
        rating=4.5,
    )
    estimate = TripEstimate(
        depot_to_pickup_km=10.0,
        pickup_to_drop_km=30.0,
        total_distance_km=40.0,
        estimated_hours=1.5,
    )

    passing = CandidateEvaluation(
        truck=truck,
        driver=driver,
        estimate=estimate,
        rule_results=(RuleResult(code="R1", passed=True), RuleResult(code="R2", passed=True)),
        score_breakdown=breakdown,
    )
    failing = CandidateEvaluation(
        truck=truck,
        driver=driver,
        estimate=estimate,
        rule_results=(
            RuleResult(code="R1", passed=True),
            RuleResult(code="R2", passed=False, reason="Over capacity"),
        ),
    )

    assert passing.passed is True
    assert failing.passed is False
