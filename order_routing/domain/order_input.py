"""Shared Pydantic v2 input model for orders (API and CSV ingestion)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from order_routing.domain.models import Order


class OrderIn(BaseModel):
    """Strict validated order payload shared by HTTP endpoints and CSV loading."""

    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(..., min_length=1)
    customer: str = Field(..., min_length=1)
    pickup_lat: float = Field(..., ge=-90.0, le=90.0, allow_inf_nan=False)
    pickup_lon: float = Field(..., ge=-180.0, le=180.0, allow_inf_nan=False)
    drop_lat: float = Field(..., ge=-90.0, le=90.0, allow_inf_nan=False)
    drop_lon: float = Field(..., ge=-180.0, le=180.0, allow_inf_nan=False)
    weight_kg: float = Field(..., gt=0.0, allow_inf_nan=False)
    volume_m3: float = Field(..., gt=0.0, allow_inf_nan=False)
    temp_controlled: StrictBool
    hazmat: StrictBool
    priority: Literal["express", "standard"]

    @field_validator("order_id", "customer", mode="before")
    @classmethod
    def _strip_non_empty_text(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("must be a string")
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be empty")
        return stripped

    @field_validator(
        "pickup_lat",
        "pickup_lon",
        "drop_lat",
        "drop_lon",
        "weight_kg",
        "volume_m3",
        mode="before",
    )
    @classmethod
    def _reject_bool_numbers(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("must be a finite number, not a boolean")
        return value

    def to_domain(self) -> Order:
        """Convert validated input into an immutable domain Order."""
        return Order(
            order_id=self.order_id,
            customer=self.customer,
            pickup_lat=float(self.pickup_lat),
            pickup_lon=float(self.pickup_lon),
            drop_lat=float(self.drop_lat),
            drop_lon=float(self.drop_lon),
            weight_kg=float(self.weight_kg),
            volume_m3=float(self.volume_m3),
            temp_controlled=self.temp_controlled,
            hazmat=self.hazmat,
            priority=self.priority,
        )

    def canonical_dict(self) -> dict[str, Any]:
        """Return canonical normalized dictionary representation for hashing."""
        return self.model_dump(mode="python")

    def payload_hash(self) -> str:
        """Compute deterministic SHA-256 fingerprint of the canonical order."""
        encoded = json.dumps(
            self.canonical_dict(),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()
