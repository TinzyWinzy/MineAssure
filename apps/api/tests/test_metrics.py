"""Prometheus exposition, bounded labels and the unhandled error path."""

from app.metrics import HttpMetrics
from app.metrics import metrics as http_metrics


def test_histogram_buckets_are_cumulative():
    registry = HttpMetrics()
    registry.observe("GET", "/a", 200, 0.003)
    registry.observe("GET", "/a", 200, 0.02)
    registry.observe("GET", "/a", 500, 3.0)
    text = registry.render()
    assert (
        'mineassure_http_requests_total{method="GET",route="/a",status="200"} 2' in text
    )
    assert (
        'mineassure_http_requests_total{method="GET",route="/a",status="500"} 1' in text
    )
    assert (
        'mineassure_http_request_duration_seconds_bucket{route="/a",le="0.005"} 1'
        in text
    )
    assert (
        'mineassure_http_request_duration_seconds_bucket{route="/a",le="0.025"} 2'
        in text
    )
    assert (
        'mineassure_http_request_duration_seconds_bucket{route="/a",le="+Inf"} 3'
        in text
    )
    assert 'mineassure_http_request_duration_seconds_count{route="/a"} 3' in text


def test_label_values_are_escaped():
    registry = HttpMetrics()
    registry.observe('GE"T', "/a\nb", 200, 0.001)
    text = registry.render()
    assert 'method="GE\\"T"' in text
    assert 'route="/a\\nb"' in text


def test_labels_use_the_route_template_not_the_raw_path(client):
    http_metrics.reset()
    client.get("/api/v1/auth/oidc/status")
    client.get("/api/v1/does-not-exist")
    text = http_metrics.render()
    assert 'route="/auth/oidc/status"' in text
    assert 'route="unmatched"' in text
    assert "does-not-exist" not in text


def test_metrics_endpoint_is_prometheus_text(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "mineassure_http_requests_total" in response.text
    assert "# TYPE mineassure_http_request_duration_seconds histogram" in response.text


def test_unhandled_error_is_a_problem_without_internals(client):
    from fastapi.testclient import TestClient

    from app.db import get_db
    from app.main import app

    def boom():
        raise RuntimeError("secret detail that must not leak")

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = boom
    try:
        # The shared client re-raises server errors by design, so this one
        # checks the response the server actually sent.
        tolerant = TestClient(app, raise_server_exceptions=False)
        response = tolerant.get(
            "/api/v1/invoices", params={"org_id": "o", "site_id": "s"}
        )
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert "secret detail" not in response.text
    assert response.json()["request_id"]


def test_metrics_requires_operator_token_when_configured(monkeypatch):
    import app.main as main_module

    monkeypatch.setattr(
        main_module.settings, "metrics_token", "operator-token-" + "0" * 32
    )
    from fastapi.testclient import TestClient

    client = TestClient(main_module.app)
    denied = client.get("/metrics")
    assert denied.status_code == 403
    allowed = client.get(
        "/metrics",
        headers={"X-Metrics-Token": "operator-token-" + "0" * 32},
    )
    assert allowed.status_code == 200
    assert "mineassure_http_requests_total" in allowed.text
