"""Stdlib-only API smoke test for CI and Docker verification."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from typing import Any


def _request(
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _wait_for_health(base_url: str, wait_seconds: int) -> dict[str, Any]:
    deadline = time.monotonic() + wait_seconds
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            status, body = _request(base_url, "GET", "/health")
            if status == 200 and body.get("status") == "ok":
                return body
        except Exception as exc:
            last_error = exc
        time.sleep(0.5)
    raise RuntimeError(f"Service did not become healthy within {wait_seconds}s: {last_error}")


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test a running Order Routing API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--wait", type=int, default=30)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    health = _wait_for_health(base, args.wait)
    print(f"GET /health -> 200 ({health})")

    dq_status, dq_body = _request(base, "GET", "/data-quality")
    _check(dq_status == 200, f"GET /data-quality failed: {dq_status} {dq_body}")
    print(f"GET /data-quality -> 200 (total findings: {dq_body['total']})")

    smoke_order = {
        "order_id": "SMOKE-001",
        "customer": "Smoke Test",
        "pickup_lat": 19.0760,
        "pickup_lon": 72.8777,
        "drop_lat": 19.1200,
        "drop_lon": 72.9000,
        "weight_kg": 500.0,
        "volume_m3": 2.0,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard",
    }
    s1, b1 = _request(base, "POST", "/orders/route", smoke_order)
    _check(s1 == 201 and b1["replayed"] is False, f"Unexpected route result: {s1} {b1}")
    print(f"POST /orders/route -> 201 (truck={b1['truck']['truck_id']})")

    s2, b2 = _request(base, "POST", "/orders/route", smoke_order)
    _check(s2 == 200 and b2["replayed"] is True, f"Unexpected replay result: {s2} {b2}")
    print("POST /orders/route (replay) -> 200 (replayed=True)")

    unroutable = {**smoke_order, "order_id": "SMOKE-UNROUTABLE", "weight_kg": 99999.0}
    s3, b3 = _request(base, "POST", "/orders/route", unroutable)
    _check(s3 == 422 and b3["error"]["code"] == "ORDER_UNROUTABLE", f"Unexpected: {s3} {b3}")
    print("POST /orders/route (overweight) -> 422 ORDER_UNROUTABLE")

    s4, b4 = _request(base, "DELETE", "/assignments/SMOKE-001")
    _check(s4 == 200 and b4["status"] == "CANCELLED", f"Unexpected cancel: {s4} {b4}")
    print("DELETE /assignments/SMOKE-001 -> 200 CANCELLED")

    print("Smoke test passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
