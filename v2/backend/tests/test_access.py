"""Phase 2 tests run only on the guarded temporary test database."""

import secrets
from datetime import timedelta

import pytest
from starlette.websockets import WebSocketDisconnect
from test_workflows import client as client
from test_workflows import login, picture, post

from app.database.db import now
from app.main import limits


@pytest.fixture(autouse=True)
def reset_limiter():
    limits.clear()


def account(c, role="viewer", **options):
    pw = secrets.token_hex(10)
    record = dict(
        name="Shift operator",
        email=secrets.token_hex(5) + "@example.com",
        site_ids=["boiler-house"],
        role=role,
        password=pw,
        mobile="123",
        employee_id="ST-9",
    )
    record.update(options)
    return post(c, "auth/register", **record), pw


def test_history_and_archive(client):
    c = client
    me = login(c)["user"]
    assert c.delete("/api/users/" + me["id"]).status_code == 409
    assert (
        c.put("/api/users/" + me["id"], json={**me, "role": "viewer"}).status_code
        == 409
    )
    key = post(c, "ingest/keys/rotate?site_id=boiler-house")["key"]
    post(c, "ingest/" + key, DeviceID="1", P1="19")
    a = c.get("/api/alarms?site_id=boiler-house").json()[0]
    user, pw = account(c, "operator")
    path = "/api/users/" + user["id"]
    login(c, user["email"], pw)
    post(c, "alarms/" + a["id"] + "/ack", note="Confirmed")
    login(c)
    assert c.delete(path).status_code == 200
    assert (
        c.get("/api/alarms?site_id=boiler-house").json()[0]["ack_by"] == user["email"]
    )
    assert any(x["action"] == "acknowledge" for x in c.get(path + "/history").json())
    r = c.get("/api/users?status=archived&q=ST-9&size=1&sort=created_at").json()
    assert r["total"] == 1 and r["items"][0]["active_sessions"] == 0
    assert (
        c.post(
            "/api/auth/login", json={"email": user["email"], "password": pw}
        ).status_code
        == 401
    )


def test_sessions_preferences_and_status(client):
    c = client
    login(c)
    user, pw = account(c)
    path = "/api/users/" + user["id"]
    first = login(c, user["email"], pw)
    assert (
        c.put(
            "/api/me/profile",
            json={"name": "Asha", "mobile": "4321", "picture": picture()},
        ).status_code
        == 200
    )
    prefs = dict(
        factory="boiler-house",
        mimic="steam-distribution",
        theme="system",
        clock="12",
        precision=3,
        timezone="UTC",
    )
    assert c.put("/api/me/preferences", json=prefs).status_code == 200
    assert (
        c.put("/api/me/preferences", json={"timezone": "NoSuchZone"}).status_code == 422
    )
    remote = login(c, user["email"], pw)["user"]
    assert remote["preferences"]["precision"] == 3 and remote["picture"] == picture()
    sessions = c.get("/api/users/me/sessions").json()
    assert len(sessions) == 2 and sum(x["current"] for x in sessions) == 1
    other = next(x for x in sessions if not x["current"])
    assert c.delete("/api/users/me/sessions?session=" + other["id"]).is_success
    login(c)
    until = (now() + timedelta(hours=1)).isoformat()
    assert c.put(
        path, json={**user, "status": "suspended", "suspended_until": until}
    ).is_success
    assert c.get(path + "/sessions").json() == []
    assert (
        c.post(
            "/api/auth/login", json={"email": user["email"], "password": pw}
        ).status_code
        == 401
    )
    newpw = secrets.token_hex(14)
    assert c.put(path, json={**user, "status": "active", "password": newpw}).is_success
    assert (
        c.post(
            "/api/auth/login", json={"email": user["email"], "password": pw}
        ).status_code
        == 401
    )
    challenge = dict(email=user["email"], password=newpw)
    assert c.post("/api/auth/login", json=challenge).json() == {"challenge": "replace"}
    assert (
        c.post(
            "/api/auth/login",
            json={**challenge, "replacement": secrets.token_urlsafe(20)},
        ).json()["user"]["id"]
        == user["id"]
    )
    c.cookies.clear()
    assert (
        c.get(
            "/api/auth/me", headers={"Authorization": "Bearer " + first["token"]}
        ).status_code
        == 401
    )


def test_organization_and_delegation(client):
    c = client
    login(c)
    org = post(
        c,
        "customers",
        name="Company East",
        accent="#0066ff",
        report_header="Operations",
        logo=picture(),
    )
    s = post(c, "sites", customer=org["name"], name="Unit A", code="A-1")["id"]
    manager, pw = account(c, "customer_admin", site_ids=[s], all_sites=True)
    login(c, manager["email"], pw)
    assert c.post("/api/customers", json={"name": "Blocked"}).status_code == 403
    assert (
        c.post(
            "/api/sites", json=dict(customer="Elsewhere", name="Blocked")
        ).status_code
        == 403
    )
    t = post(c, "sites", customer=org["name"], name="Unit B")["id"]
    assert {x["id"] for x in c.get("/api/sites").json()} == {s, t}
    assert c.get("/api/sites").json()[0]["accent"] == "#0066ff"
    payload = dict(
        name="Test", email="test@example.com", password=secrets.token_hex(12)
    )
    for role, ids in [
        ("super_admin", [s]),
        ("plant_admin", [s]),
        ("operator", ["boiler-house"]),
    ]:
        assert (
            c.post(
                "/api/auth/register", json={**payload, "role": role, "site_ids": ids}
            ).status_code
            == 403
        )
    v, _ = account(c, "viewer", site_ids=[t])
    assert c.get("/api/users?size=10").json()["total"] == 1
    assert (
        c.put(
            "/api/users/" + v["id"], json={**v, "overrides": {"users.manage": True}}
        ).status_code
        == 403
    )
    login(c)
    assert c.put(
        "/api/customers/" + org["id"], json={**org, "active": False}
    ).is_success
    assert (
        c.post(
            "/api/auth/login", json={"email": manager["email"], "password": pw}
        ).status_code
        == 401
    )


def test_custom_screen_grants_and_socket_revocation(client):
    c = client
    root = login(c)
    role = post(
        c,
        "roles",
        label="Boiler Operator " + secrets.token_hex(3),
        permissions=["mimics.view", "reports.view"],
    )
    img = post(c, "upload/image", site_id="boiler-house", data_url=picture())
    w = dict(id="single", kind="Value", x=0, y=0, tag_id="pressure")
    published = post(
        c,
        "mimics?publish=true",
        site_id="boiler-house",
        name="Private screen",
        background_url=img["url"],
        widgets=[w],
    )
    user, pw = account(c, role["name"], screen_ids=[published["id"]])
    login(c, user["email"], pw)
    assert c.get(img["url"]).is_success
    assert c.get("/api/mimics/steam-distribution?runtime=true").status_code == 403
    assert len(c.get("/api/mimics?site_id=boiler-house").json()) == 1
    for path in [
        "tags",
        "devices",
        "tags.csv",
        "alarms",
        "dashboard/summary",
        "ingest/log",
        "users",
        "audit",
    ]:
        assert c.get("/api/" + path + "?site_id=boiler-house").status_code == 403
    params = "?site_id=boiler-house&start=2026-02-01&end=2026-02-02"
    assert c.get("/api/reports" + params + "&preview=true").is_success
    assert c.get("/api/reports" + params + "&fmt=csv").status_code == 403
    assert (
        c.post(
            "/api/roles", json={"label": "Escalation", "permissions": []}
        ).status_code
        == 403
    )
    assert (
        c.get("/api/monitor?site_id=boiler-house").json()["tags"][0]["id"] == "pressure"
    )
    with c.websocket_connect("/api/ws?site_id=boiler-house") as ws:
        assert {x["id"] for x in ws.receive_json()["values"]} == {"pressure"}
        c.cookies.clear()
        r = c.put(
            "/api/roles/" + role["name"],
            json={**role, "permissions": []},
            headers={"Authorization": "Bearer " + root["token"]},
        )
        assert r.is_success, r.text
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    login(c, user["email"], pw)
    assert c.get(img["url"]).status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect("/api/ws?site_id=boiler-house"):
            pass


def test_publish_grants_and_override(client):
    c = client
    login(c)
    u, pw = account(
        c, "engineer", overrides={"designer.publish": False, "tags.export": False}
    )
    login(c, u["email"], pw)
    draft = post(c, "mimics", name="Test draft", site_id="boiler-house")
    assert (
        c.put("/api/mimics/" + draft["id"] + "?publish=true", json=draft).status_code
        == 403
    )
    assert c.get("/api/tags.csv?site_id=boiler-house").status_code == 403
    assert c.get("/api/tags?site_id=boiler-house").is_success
