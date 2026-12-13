"""Integration tests. Uses a dedicated disposable database, no production endpoints."""

import asyncio
import base64
import csv
import io
import os
import secrets
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image
from starlette.websockets import WebSocketDisconnect

from app.database.db import engine, now, run
from app.database.demo import seed
from app.main import app
from app.services.timestamps import parse


@pytest.fixture(scope="module")
def client():
    assert engine.url.database == "scada_test" and engine.url.host in (
        "localhost",
        "127.0.0.1",
    )

    async def init():
        async with engine.begin() as c:
            await run(
                c, "truncate users,customers,audit_log,migration_receipts cascade"
            )
            await run(c, "truncate login_attempts")
            await run(c, "update system_settings set policy='{}',session_hours=12")
            await seed(c)
        await engine.dispose()

    asyncio.run(init())
    with TestClient(app, base_url="http://testserver") as c:
        yield c
        c.portal.call(engine.dispose)


def login(c, email=None, pw=None):
    r = c.post(
        "/api/auth/login",
        json=dict(
            email=email or os.environ["ADMIN_EMAIL"],
            password=pw or os.environ["ADMIN_PASSWORD"],
        ),
    )
    assert r.status_code == 200, r.text
    return r.json()


def post(c, path, **data):
    r = c.post("/api/" + path, json=data)
    assert r.status_code == 200, r.text
    return r.json()


def picture():
    f = io.BytesIO()
    Image.new("RGB", (4, 5)).save(f, "PNG")
    return "data:image/png;base64," + base64.b64encode(f.getvalue()).decode()


def device(c, s):
    return post(c, "devices", site_id=s, name="Water meter", external_id="2")["id"]


def tag(c, s, d):
    return post(
        c,
        "tags",
        site_id=s,
        device_id=d,
        name="Pressure",
        param_name="P1",
        scale=2,
        offset=1,
        warning_high=10,
        critical_high=20,
        unit="bar",
    )["id"]


def key(c, s):
    return post(c, "ingest/keys/rotate?site_id=" + s)["key"]


def test_session(client):
    c = client
    assert c.get("/api/auth/me").status_code == 401
    assert c.post("/api/ingest", json={}).status_code == 401
    u = login(c)
    assert c.get("/api/auth/me").json()["role"] == "super_admin"
    assert c.post("/api/auth/logout").status_code == 200
    assert (
        c.get(
            "/api/auth/me", headers={"Authorization": "Bearer " + u["token"]}
        ).status_code
        == 401
    )
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect("/api/ws?site_id=boiler-house"):
            pass


def test_site_isolation(client):
    c = client
    login(c)
    s = post(c, "sites", name="Private", customer="Restricted")["id"]
    d = device(c, s)
    t = tag(c, s, d)
    k = key(c, s)
    a = post(c, "upload/image", site_id=s, data_url=picture())
    assert c.get(a["url"]).content.startswith(b"\x89PNG")
    m = post(
        c,
        "mimics?publish=true",
        site_id=s,
        name="Test",
        background_url=a["url"],
        widgets=[],
    )["id"]
    assert (
        c.post(
            "/api/log", headers={"X-API-Key": k}, json={"DeviceID": "2", "P1": 11}
        ).json()["accepted"]
        == 1
    )
    alarm = c.get("/api/alarms?site_id=" + s).json()[0]["id"]
    pw = secrets.token_urlsafe(16)
    for role in ["client", "plant_admin"]:
        login(c)
        email = role + "@example.com"
        post(
            c,
            "auth/register",
            email=email,
            name=role,
            password=pw,
            role=role,
            site_ids=["boiler-house"],
        )
        login(c, email, pw)
        assert [x["id"] for x in c.get("/api/sites").json()] == ["boiler-house"]
        for path in [
            "sites/" + s + "/stats",
            "users",
            "customers",
            "audit",
            "system",
            "images/" + a["id"],
            "mimics/" + m,
            "mimics/" + m + "/versions",
            "tags/" + t,
            "tags/" + t + "/history",
            "alarms",
            "mimics",
            "tags",
            "devices",
            "tags.csv",
            "ingest/log",
            "ingest/info",
            "settings",
            "sparks?ids=" + t,
            "dashboard/summary",
            "reports?start=2025-01-01&end=2026-12-31",
            "reports/all_tags?start=2025-01-01&end=2026-12-31&fmt=xlsx",
        ]:
            r = c.get("/api/" + path + ("&" if "?" in path else "?") + "site_id=" + s)
            assert r.status_code == 403, (path, r.status_code)
        for path in ["mimics/" + m, "tags/" + t, "devices/" + d, "sites/" + s]:
            assert c.delete("/api/" + path).status_code == 403
        assert c.post("/api/alarms/" + alarm + "/ack", json={}).status_code == 403
        assert (
            c.post("/api/sites/" + s + "/purge", json={"readings": True}).status_code
            == 403
        )
        assert (
            c.post("/api/devices", json=dict(site_id=s, name="wrong")).status_code
            == 403
        )
        assert c.post(
            "/api/tags", json=dict(site_id="boiler-house", device_id=d, name="wrong")
        ).status_code in (403, 422)
        assert c.post(
            "/api/mimics",
            json=dict(site_id="boiler-house", name="wrong", background_url=a["url"]),
        ).status_code in (403, 422)
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/api/ws?site_id=" + s):
                pass
        with c.websocket_connect(
            "/api/ws?site_id=boiler-house&ids=pressure," + t
        ) as ws:
            assert [v["id"] for v in ws.receive_json()["values"]] == ["pressure"]


def test_ingestion_and_alarms(client):
    c = client
    login(c)
    s = post(c, "sites", name="Gateway", customer="Test")["id"]
    d = device(c, s)
    t = tag(c, s, d)
    k = key(c, s)
    headers = {"X-API-Key": k}

    def send(body, path="log"):
        return c.post("/api/" + path, headers=headers, json=body).json()

    def alarms():
        return c.get("/api/alarms?site_id=" + s).json()

    assert c.post("/api/log", headers=headers, content="{bad").status_code == 400
    assert send({"DeviceID": "99", "P1": 7})["errors"]
    ts = (now() - timedelta(seconds=5)).isoformat()
    body = {"readings": {"DeviceId": 2, "DT": ts, "P1": "6"}}
    assert send(body)["results"][0]["value"] == 13
    assert send(body)["duplicates"] == 1
    a = alarms()[0]
    assert a["severity"] == "warning"
    post(c, "alarms/" + a["id"] + "/ack", note="Investigating")
    assert alarms()[0]["active"] and alarms()[0]["acknowledged"]
    assert (
        send(
            {"readings": [{"device_id": 2, "P1": 7}, {"deviceId": 2, "P1": "11"}]},
            "ingest",
        )["accepted"]
        == 2
    )
    assert len(alarms()) == 1 and alarms()[0]["escalated_value"] == 23
    assert (
        c.post("/api/log", headers=headers, data={"DeviceID": "2", "P1": "2"}).json()[
            "accepted"
        ]
        == 1
    )
    assert not alarms()[0]["active"]
    assert send({"DeviceID": "2", "DT": "2020-01-01", "P1": 21})["accepted"] == 1
    assert c.get("/api/tags/" + t).json()["current_value"] == 5
    assert len(c.get("/api/ingest/log?site_id=" + s).json()) == 7
    assert (
        c.post(
            "/api/tags/import?site_id=" + s,
            content=f"name,device_id,param_name\nSecond,{d},P2",
            headers={"content-type": "text/plain"},
        ).json()["imported"]
        == 1
    )
    assert (
        c.post(
            "/api/tags/import?site_id=" + s,
            content=f"name,device_id,param_name\nThird,{d},P2",
            headers={"content-type": "text/plain"},
        ).status_code
        == 409
    )
    assert post(c, "sites/" + s + "/purge", readings=False, alarms=True)["deleted"] == {
        "alarms": 1
    }


@pytest.mark.parametrize(
    "raw",
    [
        "2026-02-15T00:00:00Z",
        1771113600,
        1771113600000,
        "1771113600",
        "15/02/2026 00:00:00",
        "02/15/2026 00:00:00",
        "2026-02-15 00:00:00",
        "15-02-2026 00:00:00",
        "2026/02/15 00:00:00",
        "15/02/2026 00:00",
        "15 Feb 2026 00:00:00",
        "15 February 2026 00:00:00",
    ],
)
def test_time(raw):
    assert parse(raw) == parse("2026-02-15")


def test_large_reports(client):
    c = client
    login(c)
    s = post(c, "sites", name="Reports", customer="Test")["id"]
    t = tag(c, s, device(c, s))

    async def fill():
        async with engine.begin() as conn:
            await run(
                conn,
                """insert into readings(site_id,tag_id,ts,value,status)
   select :s,:t,'2026-01-01'::timestamptz+i*interval '1 second',i,'normal' from generate_series(1,20025) i""",
                s=s,
                t=t,
            )

    c.portal.call(fill)
    params = "?site_id=" + s + "&tag_id=" + t + "&start=2026-01-01&end=2026-01-02"
    path = "/api/reports" + params
    r = c.get(path + "&kind=single&preview=true").json()
    assert r["stats"]["avg"] == 10013 and r["count"] == 20025 and len(r["rows"]) == 100
    matrix = c.get("/api/reports/all_tags" + params).json()
    preview = c.get(path + "&preview=true").json()
    assert preview["count"] == 20025 and len(preview["rows"]) == 100
    assert len(matrix["rows"]) == 20025 and matrix["rows"][-1][t] == 20025
    for kind in ["hour", "day", "month", "availability"]:
        assert c.get(path + "&kind=" + kind).json()["count"] > 0
    result = c.get(path + "&fmt=csv")
    assert len(list(csv.reader(io.StringIO(result.text)))) == 20026
    book = load_workbook(
        io.BytesIO(c.get(path + "&kind=single&fmt=xlsx").content), read_only=True
    )
    assert sum(1 for _ in book.active.rows) == 20026
    assert c.get(path + "&kind=hour&fmt=pdf").content.startswith(b"%PDF")
    trend = c.get("/api/tags/" + t + "/history" + params + "&points=100").json()
    assert (
        trend["stats"]["max"] == 20025
        and len(trend["readings"]) <= 202
        and trend["readings"][-1]["value"] == 20025
    )


def test_publish_and_permissions(client):
    c = client
    login(c)
    s = post(c, "sites", name="Release test", customer="Test")["id"]
    first = post(c, "mimics", name="Private", site_id=s, widgets=[])
    path = "/api/mimics/" + first["id"]
    p = secrets.token_urlsafe(16)
    post(
        c,
        "auth/register",
        email="reader@example.com",
        name="Reader",
        role="client",
        site_ids=[s],
        password=p,
        can_ack=False,
    )
    login(c, "reader@example.com", p)
    assert c.get(path).status_code == 404
    assert c.get("/api/mimics?site_id=" + s).json() == []
    assert c.post("/api/alarms/not-allowed/ack", json={}).status_code == 403
    login(c)
    published = c.put(path + "?publish=true", json={**first, "name": "Released"}).json()
    assert c.put(path, json=first).status_code == 409
    assert c.put(path, json={**published, "name": "New draft"}).status_code == 200
    login(c, "reader@example.com", p)
    assert c.get(path).json()["name"] == "Released"
    assert c.get(path + "?revision=1").status_code == 403
    assert c.put(path, json=published).status_code == 403
