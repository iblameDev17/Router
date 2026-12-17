"""First-start database seeding and explicit reseed support."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from order_routing.db import repository
from order_routing.db.connection import immediate_tx
from order_routing.db.schema import apply_schema, reset_schema
from order_routing.domain.models import Driver, Truck

logger = logging.getLogger(__name__)


class EmptyFleetError(RuntimeError):
    """Raised when startup seeding produces zero valid trucks or zero valid drivers."""


def seed_database(
    conn: sqlite3.Connection,
    trucks: Sequence[Truck],
    drivers: Sequence[Driver],
    findings: Sequence[Any],
    *,
    reseed: bool = False,
) -> bool:
    """Seed fleet and findings on first run (or wipe & rebuild when reseed=True).

    Returns True if seeding was performed, False if existing state was preserved.
    """
    apply_schema(conn)

    if reseed:
        logger.warning("ORDER_ROUTING_RESEED=true: wiping existing database state and reseeding.")
        reset_schema(conn)
    elif repository.is_seeded(conn):
        return False

    if not trucks or not drivers:
        raise EmptyFleetError(
            f"Startup aborted: need at least 1 valid truck and 1 valid driver "
            f"(got {len(trucks)} trucks, {len(drivers)} drivers)."
        )

    now = datetime.now(UTC).isoformat()
    with immediate_tx(conn):
        repository.insert_trucks(conn, trucks)
        repository.insert_drivers(conn, drivers)
        repository.insert_data_quality_findings(conn, findings)
        repository.mark_seeded(conn, now)

    logger.info(
        "Seeded database with %d trucks, %d drivers, and %d data-quality findings.",
        len(trucks),
        len(drivers),
        len(findings),
    )
    return True
