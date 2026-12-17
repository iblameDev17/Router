"""Domain and service exception hierarchy mapped to unified API error codes."""

from __future__ import annotations

from typing import Any


class OrderRoutingError(Exception):
    """Base error with HTTP status, stable error code, and structured details."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


class BadRequestError(OrderRoutingError):
    """400 BAD_REQUEST."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(status_code=400, code="BAD_REQUEST", message=message, details=details)


class AssignmentNotFoundError(OrderRoutingError):
    """404 ASSIGNMENT_NOT_FOUND."""

    def __init__(self, order_id: str) -> None:
        super().__init__(
            status_code=404,
            code="ASSIGNMENT_NOT_FOUND",
            message=f"No assignment found for order {order_id!r}.",
            details={"order_id": order_id},
        )


class IdempotencyConflictError(OrderRoutingError):
    """409 IDEMPOTENCY_CONFLICT."""

    def __init__(self, order_id: str) -> None:
        super().__init__(
            status_code=409,
            code="IDEMPOTENCY_CONFLICT",
            message=(
                f"Order {order_id!r} already has an ACTIVE assignment with a different payload."
            ),
            details={"order_id": order_id},
        )


class InvalidStateTransitionError(OrderRoutingError):
    """409 INVALID_STATE_TRANSITION."""

    def __init__(self, order_id: str, message: str) -> None:
        super().__init__(
            status_code=409,
            code="INVALID_STATE_TRANSITION",
            message=message,
            details={"order_id": order_id},
        )


class OrderUnroutableError(OrderRoutingError):
    """422 ORDER_UNROUTABLE."""

    def __init__(
        self,
        order_id: str,
        blocking_rules: tuple[str, ...],
        reasons: tuple[str, ...],
    ) -> None:
        super().__init__(
            status_code=422,
            code="ORDER_UNROUTABLE",
            message="No valid driver and truck pair satisfied all routing rules.",
            details={
                "order_id": order_id,
                "blocking_rules": list(blocking_rules),
                "reasons": list(reasons),
            },
        )


class ServiceBusyError(OrderRoutingError):
    """503 SERVICE_BUSY."""

    def __init__(self, message: str = "Database write lock busy; retry shortly.") -> None:
        super().__init__(status_code=503, code="SERVICE_BUSY", message=message)
