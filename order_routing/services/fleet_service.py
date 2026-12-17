"""Fleet, health, and data-quality query service."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
from typing import Any

from order_routing.db import repository
from order_routing.db.connection import connect


class FleetService:
    """Read-only queries over fleet availability, health, and data-quality findings."""

    def __init__(self, db_path: Path, *, busy_timeout_ms: int = 5000) -> None:
        self._db_path = db_path
        self._busy_timeout_ms = busy_timeout_ms

    def health(self) -> dict[str, Any]:
        """Return DB connectivity and fleet/assignment counts."""
        with closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn:
            counts = repository.ping(conn)
        return {"status": "ok", "db": "ok", **counts}

    def list_drivers(
        self,
        *,
        depot: str | None = None,
        available_only: bool = False,
    ) -> list[dict[str, Any]]:
        """List drivers with live availability."""
        with closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn:
            return repository.list_drivers(conn, depot=depot, available_only=available_only)

    def list_trucks(
        self,
        *,
        depot: str | None = None,
        available_only: bool = False,
    ) -> list[dict[str, Any]]:
        """List trucks with live availability."""
        with closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn:
            return repository.list_trucks(conn, depot=depot, available_only=available_only)

    def get_data_quality(self) -> dict[str, Any]:
        """Return data-quality summary and findings from the DB."""
        with closing(connect(self._db_path, busy_timeout_ms=self._busy_timeout_ms)) as conn:
            findings = repository.list_data_quality_findings(conn)

        by_severity = {"INFO": 0, "WARNING": 0, "ERROR": 0}
        for finding in findings:
            sev = finding["severity"]
            by_severity[sev] = by_severity.get(sev, 0) + 1

        return {
            "total": len(findings),
            "by_severity": by_severity,
            "findings": findings,
        }
