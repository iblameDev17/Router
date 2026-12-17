"""Replay orders from a CSV file against a running Order Routing API."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from order_routing.ingest.csv_loader import load_orders_csv


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay orders.csv against /orders/route-batch.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--orders-csv", type=Path, default=Path("data/orders.csv"))
    args = parser.parse_args()

    orders, findings = load_orders_csv(args.orders_csv)
    payload = json.dumps({"orders": [o.model_dump() for o in orders]}).encode("utf-8")
    req = urllib.request.Request(
        f"{args.base_url.rstrip('/')}/orders/route-batch",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code}: {exc.read().decode('utf-8')}")
        return 1

    print(f"Quarantined from CSV: {len(findings)}")
    for finding in findings:
        print(f"  - line {finding.line_no} [{finding.record_id}] {finding.code}: {finding.message}")

    summary = body["summary"]
    print(
        f"\nBatch summary: total={summary['total']} routed={summary['routed']} "
        f"unroutable={summary['unroutable']} replayed={summary['replayed']}"
    )
    print(f"{'Order':<10} {'Outcome':<14} {'Details'}")
    print("-" * 60)
    for item in body["results"]:
        oid = item.get("order_id") or "-"
        outcome = item["outcome"]
        if outcome in {"ROUTED", "REPLAYED"}:
            asgn = item["assignment"]
            detail = f"{asgn['depot']} {asgn['truck']['truck_id']} + {asgn['driver']['driver_id']}"
        else:
            err = item.get("error", {})
            rules = err.get("details", {}).get("blocking_rules", [])
            detail = f"{err.get('code')} {rules or err.get('message', '')}"
        print(f"{oid:<10} {outcome:<14} {detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
