"""Self-tests for the toy-service instrumentation.

Required coverage:
  1. After 3 calls to POST /echo and 2 calls to GET /sum, GET /metrics returns 200.
  2. The /metrics body contains the three metric names.
  3. The /metrics body contains a line for requests_total{path="/echo",status="200"} with value >= 3.
  4. Every non-/metrics response has an X-Request-ID response header that is non-empty.
"""

import re

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_metrics_endpoint_returns_200_after_traffic():
    """GET /metrics returns 200 after 3 calls to /echo and 2 calls to /sum."""
    for _ in range(3):
        resp = client.post("/echo", json={"message": "hi"})
        assert resp.status_code == 200

    for _ in range(2):
        resp = client.get("/sum", params={"a": 1, "b": 2})
        assert resp.status_code == 200

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200


def test_metrics_body_contains_three_metric_families():
    """The /metrics body contains requests_total, request_latency_seconds, inflight_requests."""
    metrics_resp = client.get("/metrics")
    body = metrics_resp.text

    assert "requests_total" in body
    assert "request_latency_seconds" in body
    assert "inflight_requests" in body


def test_echo_counter_has_expected_value():
    """After 3 calls to /echo, requests_total{path="/echo",status="200"} >= 3."""
    for _ in range(3):
        resp = client.post("/echo", json={"message": "hello"})
        assert resp.status_code == 200

    metrics_resp = client.get("/metrics")
    body = metrics_resp.text

    match = re.search(
        r'requests_total\{path="/echo",status="200"\}\s+([0-9.eE+-]+)',
        body,
    )
    assert match is not None, "requests_total metric line for /echo not found"
    assert float(match.group(1)) >= 3


def test_x_request_id_header_set_on_every_non_metrics_response():
    """Every non-/metrics response carries a non-empty X-Request-ID header."""
    resp_echo = client.post("/echo", json={"message": "test"})
    resp_sum = client.get("/sum", params={"a": 5, "b": 7})

    assert resp_echo.headers.get("X-Request-ID")
    assert resp_sum.headers.get("X-Request-ID")