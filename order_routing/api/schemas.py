"""API request and response schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}
    request_id: str


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class BatchRouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    orders: list[Any]


class HealthResponse(BaseModel):
    status: str
    db: str
    trucks: int
    drivers: int
    active_assignments: int
