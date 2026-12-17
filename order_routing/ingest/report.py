"""Data-quality findings and fleet capability analysis."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from order_routing.constants import DEPOTS, HANDLING_HOURS, MAX_DRIVER_HOURS_PER_DAY
from order_routing.domain.models import Driver, Truck

Severity = Literal["INFO", "WARNING", "ERROR"]


@dataclass(frozen=True)
class DataQualityFinding:
    """Single data-quality or operational-exclusion finding."""

    source: str
    line_no: int | None
    record_id: str | None
    severity: Severity
    code: str
    message: str


@dataclass(frozen=True)
class DataQualityReport:
    """Aggregated data-quality findings with severity counts."""

    findings: tuple[DataQualityFinding, ...]

    def counts_by_severity(self) -> dict[str, int]:
        """Count findings grouped by severity level."""
        counts: dict[str, int] = {"INFO": 0, "WARNING": 0, "ERROR": 0}
        for finding in self.findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        """Serialize report summary and findings list."""
        return {
            "total": len(self.findings),
            "by_severity": self.counts_by_severity(),
            "findings": [
                {
                    "source": f.source,
                    "line_no": f.line_no,
                    "record_id": f.record_id,
                    "severity": f.severity,
                    "code": f.code,
                    "message": f.message,
                }
                for f in self.findings
            ],
        }


def analyze_fleet_quality(
    trucks: Sequence[Truck],
    drivers: Sequence[Driver],
) -> list[DataQualityFinding]:
    """Identify operational exclusions and depot capability gaps in a valid fleet."""
    findings: list[DataQualityFinding] = []

    for truck in trucks:
        if truck.status == "maintenance":
            findings.append(
                DataQualityFinding(
                    source="trucks.csv",
                    line_no=None,
                    record_id=truck.truck_id,
                    severity="WARNING",
                    code="TRUCK_IN_MAINTENANCE",
                    message=(
                        f"Truck {truck.truck_id} ({truck.depot}, {truck.type}) is in maintenance."
                    ),
                )
            )

    name_to_ids: dict[str, list[str]] = defaultdict(list)
    hazmat_by_depot: dict[str, int] = dict.fromkeys(DEPOTS, 0)
    hours_cutoff = MAX_DRIVER_HOURS_PER_DAY - HANDLING_HOURS

    for driver in drivers:
        name_to_ids[driver.name.strip().lower()].append(driver.driver_id)
        if not driver.on_duty:
            findings.append(
                DataQualityFinding(
                    source="drivers.csv",
                    line_no=None,
                    record_id=driver.driver_id,
                    severity="WARNING",
                    code="DRIVER_OFF_DUTY",
                    message=f"Driver {driver.driver_id} ({driver.depot}) is off duty.",
                )
            )
        else:
            if driver.hazmat_certified and driver.depot in hazmat_by_depot:
                hazmat_by_depot[driver.depot] += 1
            if driver.hours_driven_today >= hours_cutoff:
                findings.append(
                    DataQualityFinding(
                        source="drivers.csv",
                        line_no=None,
                        record_id=driver.driver_id,
                        severity="WARNING",
                        code="DRIVER_HOURS_EXHAUSTED",
                        message=(
                            f"Driver {driver.driver_id} ({driver.depot}) has "
                            f"{driver.hours_driven_today}h driven today (no trip capacity left)."
                        ),
                    )
                )

    for ids in name_to_ids.values():
        if len(ids) > 1:
            findings.append(
                DataQualityFinding(
                    source="drivers.csv",
                    line_no=None,
                    record_id=",".join(ids),
                    severity="INFO",
                    code="DUPLICATE_DRIVER_NAME",
                    message=f"Multiple driver IDs share the same name: {', '.join(ids)}.",
                )
            )

    for depot, count in sorted(hazmat_by_depot.items()):
        if count == 0:
            findings.append(
                DataQualityFinding(
                    source="drivers.csv",
                    line_no=None,
                    record_id=depot,
                    severity="WARNING",
                    code="DEPOT_NO_HAZMAT_DRIVER",
                    message=f"Depot {depot} has 0 on-duty hazmat-certified drivers.",
                )
            )

    return findings
