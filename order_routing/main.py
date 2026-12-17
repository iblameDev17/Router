"""FastAPI application factory and lifespan wiring."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing

from fastapi import FastAPI

from order_routing.api.errors import register_exception_handlers
from order_routing.api.middleware import RequestContextMiddleware
from order_routing.api.routes_assignments import router as assignments_router
from order_routing.api.routes_fleet import router as fleet_router
from order_routing.api.routes_health import router as health_router
from order_routing.api.routes_orders import router as orders_router
from order_routing.config import Settings
from order_routing.db.connection import connect
from order_routing.db.seed import seed_database
from order_routing.ingest.csv_loader import load_fleet_from_dir
from order_routing.logging_setup import configure_logging
from order_routing.services.assignment_service import AssignmentService
from order_routing.services.fleet_service import FleetService
from order_routing.services.routing_service import RoutingService


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application."""
    resolved_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved_settings.log_level)
        trucks, drivers, findings = load_fleet_from_dir(resolved_settings.data_dir)
        with closing(
            connect(
                resolved_settings.db_path,
                busy_timeout_ms=resolved_settings.busy_timeout_ms,
            )
        ) as conn:
            seed_database(conn, trucks, drivers, findings, reseed=resolved_settings.reseed)

        app.state.settings = resolved_settings
        app.state.routing_service = RoutingService(
            resolved_settings.db_path,
            busy_timeout_ms=resolved_settings.busy_timeout_ms,
        )
        app.state.assignment_service = AssignmentService(
            resolved_settings.db_path,
            busy_timeout_ms=resolved_settings.busy_timeout_ms,
        )
        app.state.fleet_service = FleetService(
            resolved_settings.db_path,
            busy_timeout_ms=resolved_settings.busy_timeout_ms,
        )
        yield

    app = FastAPI(
        title="Order Routing API",
        version="1.0.0",
        description="Routes delivery orders to the best valid driver and truck pair.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(fleet_router)
    app.include_router(orders_router)
    app.include_router(assignments_router)
    return app


app = create_app()
