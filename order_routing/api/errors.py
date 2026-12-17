"""Unified API error envelope and exception handlers."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from order_routing.domain.errors import OrderRoutingError

logger = logging.getLogger(__name__)


def _request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    if isinstance(rid, str) and rid:
        return rid
    return str(uuid.uuid4())


def error_response(
    *,
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Build a JSONResponse matching the unified error envelope with X-Request-ID."""
    rid = _request_id(request)
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": rid,
        }
    }
    return JSONResponse(
        status_code=status_code,
        content=body,
        headers={"X-Request-ID": rid},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register unified error handlers on the FastAPI application."""

    @app.exception_handler(OrderRoutingError)
    async def _handle_domain_error(request: Request, exc: OrderRoutingError) -> JSONResponse:
        level = logging.WARNING if exc.status_code < 500 else logging.ERROR
        logger.log(
            level,
            "domain_error code=%s status=%s request_id=%s message=%s",
            exc.code,
            exc.status_code,
            _request_id(request),
            exc.message,
        )
        return error_response(
            request=request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        errors = exc.errors()
        is_json_decode = any(err.get("type") == "json_invalid" for err in errors)
        if is_json_decode:
            return error_response(
                request=request,
                status_code=400,
                code="BAD_REQUEST",
                message="Malformed JSON request body.",
                details={"errors": errors},
            )
        return error_response(
            request=request,
            status_code=422,
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            details={"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "BAD_REQUEST" if exc.status_code == 400 else f"HTTP_{exc.status_code}"
        return error_response(
            request=request,
            status_code=exc.status_code,
            code=code,
            message=str(exc.detail),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
        rid = _request_id(request)
        logger.exception("unhandled_error request_id=%s", rid)
        return error_response(
            request=request,
            status_code=500,
            code="INTERNAL_ERROR",
            message="An unexpected internal error occurred.",
        )
