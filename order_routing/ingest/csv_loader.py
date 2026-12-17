"""CSV ingestion, validation, and quarantine for trucks, drivers, and orders."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from order_routing.constants import DEPOTS
from order_routing.domain.models import Driver, Truck
from order_routing.domain.order_input import OrderIn
from order_routing.ingest.report import DataQualityFinding, analyze_fleet_quality


def parse_csv_bool(raw: str | None) -> bool:
    """Strictly parse CSV boolean strings ('true' or 'false', case-insensitive)."""
    if raw is None:
        raise ValueError("missing boolean value")
    normalized = raw.strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ValueError(f"invalid boolean {raw!r}; expected 'true' or 'false'")


class _TruckRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    truck_id: str = Field(..., min_length=1)
    type: str = Field(..., min_length=1)
    capacity_kg: float = Field(..., gt=0.0, allow_inf_nan=False)
    capacity_m3: float = Field(..., gt=0.0, allow_inf_nan=False)
    gvw_kg: int = Field(..., gt=0)
    refrigerated: bool
    hazmat_approved: bool
    depot: str
    status: Literal["available", "maintenance"]

    @field_validator("truck_id", "type", "depot", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("must be a string")
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty")
        return stripped

    @field_validator("depot")
    @classmethod
    def _valid_depot(cls, value: str) -> str:
        if value not in DEPOTS:
            raise ValueError(f"unknown depot {value!r}")
        return value


class _DriverRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    licence_class: Literal["LMV", "HMV"]
    hazmat_certified: bool
    depot: str
    hours_driven_today: float = Field(..., ge=0.0, allow_inf_nan=False)
    on_duty: bool
    rating: float = Field(..., ge=1.0, le=5.0, allow_inf_nan=False)

    @field_validator("driver_id", "name", "depot", "licence_class", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("must be a string")
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty")
        return stripped

    @field_validator("depot")
    @classmethod
    def _valid_depot(cls, value: str) -> str:
        if value not in DEPOTS:
            raise ValueError(f"unknown depot {value!r}")
        return value


def _read_csv_rows(path: Path) -> list[tuple[int, dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [(line_no, row) for line_no, row in enumerate(reader, start=2)]


def load_trucks_csv(path: Path) -> tuple[list[Truck], list[DataQualityFinding]]:
    """Load and validate trucks CSV, quarantining invalid or duplicate rows."""
    trucks: list[Truck] = []
    findings: list[DataQualityFinding] = []
    seen_ids: set[str] = set()
    source = path.name

    for line_no, raw in _read_csv_rows(path):
        record_id = (raw.get("truck_id") or "").strip() or None
        try:
            parsed = _TruckRowIn(
                truck_id=raw.get("truck_id", ""),
                type=raw.get("type", ""),
                capacity_kg=raw.get("capacity_kg", ""),  # type: ignore[arg-type]
                capacity_m3=raw.get("capacity_m3", ""),  # type: ignore[arg-type]
                gvw_kg=raw.get("gvw_kg", ""),  # type: ignore[arg-type]
                refrigerated=parse_csv_bool(raw.get("refrigerated")),
                hazmat_approved=parse_csv_bool(raw.get("hazmat_approved")),
                depot=raw.get("depot", ""),
                status=raw.get("status", "").strip(),  # type: ignore[arg-type]
            )
        except (ValidationError, ValueError) as exc:
            findings.append(
                DataQualityFinding(
                    source=source,
                    line_no=line_no,
                    record_id=record_id,
                    severity="ERROR",
                    code="INVALID_ROW",
                    message=str(exc),
                )
            )
            continue

        if parsed.truck_id in seen_ids:
            findings.append(
                DataQualityFinding(
                    source=source,
                    line_no=line_no,
                    record_id=parsed.truck_id,
                    severity="ERROR",
                    code="DUPLICATE_ID",
                    message=f"Duplicate truck_id {parsed.truck_id!r} quarantined.",
                )
            )
            continue

        seen_ids.add(parsed.truck_id)
        trucks.append(
            Truck(
                truck_id=parsed.truck_id,
                type=parsed.type,
                capacity_kg=float(parsed.capacity_kg),
                capacity_m3=float(parsed.capacity_m3),
                gvw_kg=parsed.gvw_kg,
                refrigerated=parsed.refrigerated,
                hazmat_approved=parsed.hazmat_approved,
                depot=parsed.depot,
                status=parsed.status,
            )
        )

    return trucks, findings


def load_drivers_csv(path: Path) -> tuple[list[Driver], list[DataQualityFinding]]:
    """Load and validate drivers CSV, quarantining invalid or duplicate rows."""
    drivers: list[Driver] = []
    findings: list[DataQualityFinding] = []
    seen_ids: set[str] = set()
    source = path.name

    for line_no, raw in _read_csv_rows(path):
        record_id = (raw.get("driver_id") or "").strip() or None
        try:
            parsed = _DriverRowIn(
                driver_id=raw.get("driver_id", ""),
                name=raw.get("name", ""),
                licence_class=raw.get("licence_class", ""),  # type: ignore[arg-type]
                hazmat_certified=parse_csv_bool(raw.get("hazmat_certified")),
                depot=raw.get("depot", ""),
                hours_driven_today=raw.get("hours_driven_today", ""),  # type: ignore[arg-type]
                on_duty=parse_csv_bool(raw.get("on_duty")),
                rating=raw.get("rating", ""),  # type: ignore[arg-type]
            )
        except (ValidationError, ValueError) as exc:
            findings.append(
                DataQualityFinding(
                    source=source,
                    line_no=line_no,
                    record_id=record_id,
                    severity="ERROR",
                    code="INVALID_ROW",
                    message=str(exc),
                )
            )
            continue

        if parsed.driver_id in seen_ids:
            findings.append(
                DataQualityFinding(
                    source=source,
                    line_no=line_no,
                    record_id=parsed.driver_id,
                    severity="ERROR",
                    code="DUPLICATE_ID",
                    message=f"Duplicate driver_id {parsed.driver_id!r} quarantined.",
                )
            )
            continue

        seen_ids.add(parsed.driver_id)
        drivers.append(
            Driver(
                driver_id=parsed.driver_id,
                name=parsed.name,
                licence_class=parsed.licence_class,
                hazmat_certified=parsed.hazmat_certified,
                depot=parsed.depot,
                hours_driven_today=float(parsed.hours_driven_today),
                on_duty=parsed.on_duty,
                rating=float(parsed.rating),
            )
        )

    return drivers, findings


def load_orders_csv(path: Path) -> tuple[list[OrderIn], list[DataQualityFinding]]:
    """Load and validate orders CSV through shared OrderIn, quarantining bad/duplicate rows."""
    orders: list[OrderIn] = []
    findings: list[DataQualityFinding] = []
    seen_ids: set[str] = set()
    source = path.name

    for line_no, raw in _read_csv_rows(path):
        record_id = (raw.get("order_id") or "").strip() or None
        try:
            parsed = OrderIn(
                order_id=raw.get("order_id", ""),
                customer=raw.get("customer", ""),
                pickup_lat=raw.get("pickup_lat", ""),  # type: ignore[arg-type]
                pickup_lon=raw.get("pickup_lon", ""),  # type: ignore[arg-type]
                drop_lat=raw.get("drop_lat", ""),  # type: ignore[arg-type]
                drop_lon=raw.get("drop_lon", ""),  # type: ignore[arg-type]
                weight_kg=raw.get("weight_kg", ""),  # type: ignore[arg-type]
                volume_m3=raw.get("volume_m3", ""),  # type: ignore[arg-type]
                temp_controlled=parse_csv_bool(raw.get("temp_controlled")),
                hazmat=parse_csv_bool(raw.get("hazmat")),
                priority=raw.get("priority", "").strip(),  # type: ignore[arg-type]
            )
        except (ValidationError, ValueError) as exc:
            findings.append(
                DataQualityFinding(
                    source=source,
                    line_no=line_no,
                    record_id=record_id,
                    severity="ERROR",
                    code="INVALID_ROW",
                    message=str(exc),
                )
            )
            continue

        if parsed.order_id in seen_ids:
            findings.append(
                DataQualityFinding(
                    source=source,
                    line_no=line_no,
                    record_id=parsed.order_id,
                    severity="ERROR",
                    code="DUPLICATE_ID",
                    message=f"Duplicate order_id {parsed.order_id!r} quarantined.",
                )
            )
            continue

        seen_ids.add(parsed.order_id)
        orders.append(parsed)

    return orders, findings


def load_fleet_from_dir(
    data_dir: Path,
) -> tuple[list[Truck], list[Driver], list[DataQualityFinding]]:
    """Load trucks and drivers from data_dir and append fleet capability findings."""
    trucks, truck_findings = load_trucks_csv(data_dir / "trucks.csv")
    drivers, driver_findings = load_drivers_csv(data_dir / "drivers.csv")
    fleet_findings = analyze_fleet_quality(trucks, drivers)
    return trucks, drivers, [*truck_findings, *driver_findings, *fleet_findings]
