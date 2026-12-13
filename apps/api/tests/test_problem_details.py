"""RFC 9457 error envelope is emitted on every failure path."""

PROBLEM = "application/problem+json"


def test_unknown_route_returns_problem_json(client):
    response = client.get("/api/v1/not-a-route")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["type"] == "about:blank"
    assert body["title"] == "Not Found"
    assert body["status"] == 404
    assert body["detail"]
    assert body["instance"] == "/api/v1/not-a-route"
    assert body["error"]["code"] == "404"


def test_validation_error_carries_errors_extension(client):
    response = client.post("/api/v1/auth/dev-login", json={})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM)
    body = response.json()
    assert body["code"] == "validation"
    assert isinstance(body["detail"], str)
    assert body["errors"]


def test_http_exception_keeps_legacy_detail(client):
    response = client.get(
        "/api/v1/audit/checkpoint", params={"org_id": "x", "site_id": "y"}
    )
    assert response.status_code == 401
    body = response.json()
    assert body["detail"] == "missing credentials"
    assert body["error"]["message"] == "missing credentials"
