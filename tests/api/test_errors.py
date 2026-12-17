"""API tests for unified error envelope across malformed, validation, HTTP, and 500 errors."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_malformed_json_and_validation_and_http_errors(api_client: TestClient) -> None:
    bad_json = api_client.post(
        "/orders/route",
        content="{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert bad_json.status_code == 400
    assert bad_json.json()["error"]["code"] == "BAD_REQUEST"
    assert "X-Request-ID" in bad_json.headers

    bad_fields = api_client.post(
        "/orders/route",
        json={"order_id": "O1", "extra_field": 1},
    )
    assert bad_fields.status_code == 422
    err = bad_fields.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["request_id"] == bad_fields.headers["X-Request-ID"]

    not_found = api_client.get("/does-not-exist")
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "HTTP_404"


def test_unhandled_exception_returns_safe_500_envelope(
    api_client: TestClient,
    monkeypatch,
) -> None:
    def crash(*_args, **_kwargs):
        raise RuntimeError("secret stack detail")

    monkeypatch.setattr("order_routing.services.fleet_service.FleetService.list_trucks", crash)
    resp = api_client.get("/trucks")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "secret stack detail" not in resp.text
