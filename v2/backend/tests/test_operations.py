import base64
import os
import time
import secrets
from datetime import timedelta
from cryptography.fernet import Fernet
from test_workflows import client, login, post, key
from app.core.factors import code
from app.database.db import now
from app.services.timestamps import parse


def test_settings_login_and_mfa(client, monkeypatch):
    c = client
    monkeypatch.setenv("MFA_KEY", Fernet.generate_key().decode())
    login(c)
    path = "/api/system"
    assert c.get("/api/system/info").json()["mfa_available"]
    assert c.put(path, json={"timezone": "unknown"}).status_code == 422
    assert (
        c.put(path, json={"attempts": 3, "timezone": "UTC", "session_hours": 6}).json()[
            "session_hours"
        ]
        == 6
    )
    assert c.get("/api/defaults").json()["timezone"] == "UTC"
    assert (
        c.post(
            "/api/auth/logout", headers={"Origin": "https://unrelated.invalid"}
        ).status_code
        == 403
    )
    pw = os.environ["ADMIN_PASSWORD"]
    seed = post(c, "me/mfa/start", current=pw)["seed"]
    tick = int(time.time()) // 30

    def otp(i):
        return code(base64.b32decode(seed), i)

    post(c, "me/mfa/confirm", current=pw, code=otp(tick - 1))
    post(c, "auth/logout")
    body = dict(email=os.environ["ADMIN_EMAIL"], password=pw)
    assert post(c, "auth/login", **body) == {"challenge": "otp"}
    assert c.get("/api/auth/me").status_code == 401
    assert (
        post(c, "auth/login", **body, code=otp(tick))["user"]["role"] == "super_admin"
    )
    assert (
        c.post("/api/auth/login", json={**body, "code": otp(tick)}).status_code == 401
    )
    post(c, "me/mfa/disable", current=pw, code=otp(tick + 1))
    for i in range(4):
        r = c.post(
            "/api/auth/login",
            json={"email": "unknown@example.com", "password": secrets.token_urlsafe()},
        )
    assert r.status_code == 429
    events = c.get("/api/audit?result=failed").json()
    assert events and all(x["result"] == "failed" for x in events)
    data = c.get("/api/audit?download=true").text
    assert "update settings" in data and seed not in data and pw not in data
    assert any(
        "session_hours" in x["changes"] for x in c.get("/api/audit?q=settings").json()
    )


def test_sender_contract(client):
    c = client
    login(c)
    s = post(
        c, "sites", name="Verification", customer="Gateway QA", timezone="Asia/Kolkata"
    )["id"]
    d = post(c, "devices", site_id=s, name="Meter", external_id="1")["id"]
    t = post(
        c,
        "tags",
        site_id=s,
        device_id=d,
        name="Temperature",
        param_name="Eleven",
        scale=0.1,
        offset=1,
        unit="°C",
    )["id"]
    token = key(c, s)
    local = now() - timedelta(seconds=2) + timedelta(hours=5, minutes=30)
    example = {
        "readings": {
            "DeviceID": "1",
            "DT": local.strftime("%d/%m/%Y %H:%M:%S"),
            "Eleven": "1212",
        }
    }

    def send(data):
        return c.post("/api/log", headers={"X-API-Key": token}, json=data).json()

    result = send(example)["results"][0]
    assert (
        result["value"] == 122.2
        and abs((now() - parse(result["ts"])).total_seconds()) < 10
    )
    assert send(example)["duplicates"] == 1
    assert (
        send([{"device_id": "1", "DT": "2024-01-01", "Eleven": 999}])["accepted"] == 1
    )
    assert send({"DeviceId": "1", "unmapped": token})["errors"]
    monitor = c.get("/api/ingest/monitor?site_id=" + s).json()
    assert (
        monitor["requests"] == 4
        and monitor["accepted"] == 2
        and monitor["late"] == 1
        and monitor["mapping_errors"] == 1
        and monitor["fresh"]
    )
    assert token not in c.get("/api/ingest/log?site_id=" + s).text
    assert c.get("/api/tags/" + t).json()["current_value"] == 122.2
    assert len(c.get("/api/tags?limit=1&search=Eleven&site_id=" + s).json()) == 1
    with c.websocket_connect("/api/ws?site_id=" + s) as ws:
        assert ws.receive_json()["values"][0]["value"] == 122.2
    assert c.get("/api/tags/" + t + "/history").json()["stats"]["total"] == 1
    with __import__("unittest.mock", fromlist=["patch"]).patch.dict(
        os.environ,
        {"APP_ENV": "production", "ALLOWED_ORIGINS": "https://testing.example"},
    ):
        assert (
            c.put(
                "/api/settings?site_id=" + s, json={"simulator_enabled": True}
            ).status_code
            == 403
        )
        assert (
            c.put(
                "/api/settings?site_id=" + s,
                headers={"Origin": "https://testing.example"},
                json={"simulator_enabled": True},
            ).status_code
            == 403
        )
