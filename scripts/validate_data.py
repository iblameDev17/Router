"""Print a human-readable data-quality report for the fleet and orders CSVs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from order_routing.config import Settings
from order_routing.ingest.csv_loader import load_fleet_from_dir, load_orders_csv
from order_routing.ingest.report import DataQualityReport


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate fleet and order CSV files.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Settings.from_env().data_dir,
        help="Directory containing trucks.csv, drivers.csv, and orders.csv",
    )
    args = parser.parse_args()

    trucks, drivers, fleet_findings = load_fleet_from_dir(args.data_dir)
    orders_path = args.data_dir / "orders.csv"
    orders, order_findings = load_orders_csv(orders_path) if orders_path.exists() else ([], [])

    report = DataQualityReport(findings=(*fleet_findings, *order_findings))
    counts = report.counts_by_severity()

    print(f"Data directory: {args.data_dir}")
    print(
        f"Valid trucks: {len(trucks)} | Valid drivers: {len(drivers)} | Valid orders: {len(orders)}"
    )
    print(
        f"Findings: {len(report.findings)} "
        f"(ERROR={counts['ERROR']}, WARNING={counts['WARNING']}, INFO={counts['INFO']})"
    )
    for finding in report.findings:
        loc = f":{finding.line_no}" if finding.line_no is not None else ""
        rec = f" [{finding.record_id}]" if finding.record_id else ""
        print(
            f"- [{finding.severity}] {finding.source}{loc}{rec} {finding.code}: {finding.message}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
