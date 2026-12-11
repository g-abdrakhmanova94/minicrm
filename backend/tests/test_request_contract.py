import pytest


@pytest.mark.parametrize(
    ("method", "route", "payload"),
    [
        ("POST", "/api/clients", {"name": "Demo client", "email": "new-demo@example.org"}),
        ("PATCH", "/api/clients/{client}", {"name": "Updated client", "email": "update-demo@example.org"}),
        ("POST", "/api/tickets", {"client_id": "{client}", "title": "New request"}),
        ("PATCH", "/api/tickets/{ticket}", {"title": "Updated request"}),
    ],
)
def test_request_validation_rejects_unknown_fields(sample, method, route, payload):
    (http, _, _), client, ticket = sample
    url = route.format(client=client["id"], ticket=ticket["id"])
    body = dict(payload)
    if body.get("client_id") == "{client}":
        body["client_id"] = client["id"]
    before_clients = http.get("/api/clients").json()
    before_tickets = http.get("/api/tickets").json()

    response = http.request(method, url, json={**body, "client_note": "local-validation-marker"})

    assert response.status_code == 422
    assert "local-validation-marker" not in response.text
    assert any(
        item["loc"] == ["body", "client_note"] and item["type"] == "extra_forbidden"
        for item in response.json()["detail"]
    )
    assert http.get("/api/clients").json() == before_clients
    assert http.get("/api/tickets").json() == before_tickets



@pytest.mark.parametrize("origin", ["http://localhost:8080", "http://127.0.0.1:8080"])
def test_local_origins_can_save_client(env, origin):
    http, _, _ = env
    response = http.post(
        "/api/clients",
        headers={"Origin": origin},
        json={"name": "Demo client", "email": "new-demo@example.org"},
    )

    assert response.status_code == 201
    assert response.headers["Access-Control-Allow-Origin"] == origin


@pytest.mark.parametrize("origin", ["https://example.org", "null"])
def test_browser_origin_guard_preserves_records(sample, origin):
    (http, _, _), _, ticket = sample
    before = http.get(f"/api/tickets/{ticket['id']}").json()
    before_events = http.get(f"/api/tickets/{ticket['id']}/events").json()

    response = http.patch(
        f"/api/tickets/{ticket['id']}",
        headers={"Origin": origin},
        json={"title": "Expected local-only edit"},
    )

    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response.headers
    assert http.get(f"/api/tickets/{ticket['id']}").json() == before
    assert http.get(f"/api/tickets/{ticket['id']}/events").json() == before_events


def test_preflight_observes_origin_policy(env):
    http, _, _ = env
    headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "Content-Type"}

    allowed = http.options("/api/clients", headers={**headers, "Origin": "http://localhost:8080"})
    denied = http.options("/api/clients", headers={**headers, "Origin": "https://example.org"})

    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:8080"
    assert denied.status_code == 400
    assert "Access-Control-Allow-Origin" not in denied.headers
