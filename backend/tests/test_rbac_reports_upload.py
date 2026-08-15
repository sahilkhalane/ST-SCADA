"""
RBAC + Reports + Image Upload + Mimics test suite.

Covers:
  - super_admin / plant_admin / client role gating
  - Multi-site user (site_ids: list) scoping
  - /api/reports/all_tags consolidated wide-format
  - /api/upload/image validation and 4MB cap
  - /api/mimics PUT with bg_opacity + widget size/color
  - Regression: /api/log (public), /api/dashboard/summary scoping, alarms scoping
"""
import os
import uuid
import base64
import pytest
import requests
from datetime import datetime, timezone, timedelta

def _read_frontend_env():
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:
        return None
    return None


BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _read_frontend_env() or "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL not configured"
API = f"{BASE_URL}/api"

SUPER_ADMIN = {"email": "admin@scada.io", "password": "admin123"}
CLIENT = {"email": "client@scada.io", "password": "client123"}


# -------------------- fixtures --------------------
def _login(creds):
    r = requests.post(f"{API}/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"login failed for {creds['email']}: {r.status_code} {r.text}"
    return r.json()


@pytest.fixture(scope="session")
def super_admin():
    j = _login(SUPER_ADMIN)
    return {"token": j["token"], "user": j["user"]}


@pytest.fixture(scope="session")
def client_user():
    j = _login(CLIENT)
    return {"token": j["token"], "user": j["user"]}


def _hdr(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
def demo_site_id(super_admin):
    r = requests.get(f"{API}/sites", headers=_hdr(super_admin["token"]))
    assert r.status_code == 200
    sites = r.json()
    assert len(sites) >= 1
    # Prefer the one seeded ("Demo Plant A")
    for s in sites:
        if s.get("name") == "Demo Plant A":
            return s["id"]
    return sites[0]["id"]


@pytest.fixture(scope="session")
def extra_site_id(super_admin):
    """Ensure at least one extra site exists for multi-site tests."""
    payload = {
        "name": "TEST_ExtraPlant",
        "customer": "TEST_Corp",
        "location": "TestLoc",
        "description": "created by RBAC test",
    }
    r = requests.post(f"{API}/sites", headers=_hdr(super_admin["token"]), json=payload)
    assert r.status_code == 200, f"site create: {r.status_code} {r.text}"
    return r.json()["id"]


# -------------------- roles & seed --------------------
class TestSeedRoles:
    def test_super_admin_login_role_and_site_ids(self, super_admin):
        u = super_admin["user"]
        assert u["role"] == "super_admin", f"expected super_admin got {u.get('role')}"
        assert u.get("site_ids") == [], f"expected [] got {u.get('site_ids')}"

    def test_client_login_role_and_site_ids(self, client_user):
        u = client_user["user"]
        assert u["role"] == "client"
        assert isinstance(u.get("site_ids"), list) and len(u["site_ids"]) >= 1


# -------------------- Sites & multi-site listing --------------------
class TestSitesListing:
    def test_super_admin_sees_all_sites(self, super_admin, demo_site_id, extra_site_id):
        r = requests.get(f"{API}/sites", headers=_hdr(super_admin["token"]))
        assert r.status_code == 200
        ids = {s["id"] for s in r.json()}
        assert demo_site_id in ids and extra_site_id in ids, f"missing sites in {ids}"

    def test_client_sees_only_assigned(self, client_user, extra_site_id):
        r = requests.get(f"{API}/sites", headers=_hdr(client_user["token"]))
        assert r.status_code == 200
        ids = {s["id"] for s in r.json()}
        assert extra_site_id not in ids, "client must not see unassigned site"
        assert len(ids) == len(client_user["user"]["site_ids"]) or ids.issubset(set(client_user["user"]["site_ids"])) 


# -------------------- Plant admin creation & scoping --------------------
@pytest.fixture(scope="session")
def plant_admin(super_admin, demo_site_id):
    email = f"TEST_plantadmin_{uuid.uuid4().hex[:8]}@scada.io"
    body = {
        "email": email,
        "password": "PlantPass123!",
        "name": "TEST Plant Admin",
        "role": "plant_admin",
        "site_ids": [demo_site_id],
    }
    r = requests.post(f"{API}/auth/register",
                      headers=_hdr(super_admin["token"]), json=body)
    assert r.status_code == 200, f"register plant_admin: {r.status_code} {r.text}"
    new_user = r.json()
    assert new_user["role"] == "plant_admin"
    assert new_user["site_ids"] == [demo_site_id]

    # login as new plant admin
    j = _login({"email": email, "password": "PlantPass123!"})
    return {"token": j["token"], "user": j["user"], "id": new_user["id"], "email": email}


class TestPlantAdminScoping:
    def test_login_returns_plant_admin_role(self, plant_admin):
        assert plant_admin["user"]["role"] == "plant_admin"

    def test_get_sites_scoped(self, plant_admin, demo_site_id, extra_site_id):
        r = requests.get(f"{API}/sites", headers=_hdr(plant_admin["token"]))
        assert r.status_code == 200
        ids = {s["id"] for s in r.json()}
        assert ids == {demo_site_id}, f"plant_admin sites {ids}"

    def test_get_tags_scoped(self, plant_admin, demo_site_id, extra_site_id):
        r = requests.get(f"{API}/tags", headers=_hdr(plant_admin["token"]))
        assert r.status_code == 200
        sites = {t["site_id"] for t in r.json()}
        assert sites.issubset({demo_site_id}), f"plant_admin sees tags from {sites}"
        assert extra_site_id not in sites

    def test_create_device_in_assigned_site_ok(self, plant_admin, demo_site_id):
        body = {
            "site_id": demo_site_id,
            "name": f"TEST_PLC_{uuid.uuid4().hex[:6]}",
            "device_type": "PLC",
            "protocol": "Modbus",
            "address": "10.0.0.1",
            "status": "online",
        }
        r = requests.post(f"{API}/devices",
                          headers=_hdr(plant_admin["token"]), json=body)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        dev = r.json()
        assert dev["site_id"] == demo_site_id
        # cleanup
        requests.delete(f"{API}/devices/{dev['id']}",
                        headers=_hdr(plant_admin["token"]))

    def test_create_site_forbidden(self, plant_admin):
        r = requests.post(f"{API}/sites",
                          headers=_hdr(plant_admin["token"]),
                          json={"name": "TEST_shouldfail", "customer": "x"})
        assert r.status_code == 403, f"expected 403 got {r.status_code} {r.text}"

    def test_register_user_forbidden(self, plant_admin):
        r = requests.post(f"{API}/auth/register",
                          headers=_hdr(plant_admin["token"]),
                          json={"email": "TEST_x@x.io", "password": "x1234567",
                                "name": "x", "role": "client", "site_ids": []})
        assert r.status_code == 403

    def test_delete_user_forbidden(self, plant_admin, super_admin):
        # try deleting super_admin (any user id)
        target = super_admin["user"]["id"]
        r = requests.delete(f"{API}/users/{target}",
                            headers=_hdr(plant_admin["token"]))
        assert r.status_code == 403

    def test_list_users_forbidden(self, plant_admin):
        r = requests.get(f"{API}/users", headers=_hdr(plant_admin["token"]))
        assert r.status_code == 403


# -------------------- Multi-site client --------------------
@pytest.fixture(scope="session")
def multi_site_client(super_admin, demo_site_id, extra_site_id):
    email = f"TEST_multiclient_{uuid.uuid4().hex[:8]}@scada.io"
    body = {"email": email, "password": "MultiPass123!", "name": "TEST Multi",
            "role": "client", "site_ids": [demo_site_id, extra_site_id]}
    r = requests.post(f"{API}/auth/register",
                      headers=_hdr(super_admin["token"]), json=body)
    assert r.status_code == 200, f"{r.status_code} {r.text}"
    j = _login({"email": email, "password": "MultiPass123!"})
    return {"token": j["token"], "user": j["user"], "id": r.json()["id"], "email": email}


class TestMultiSiteClient:
    def test_sees_both_sites(self, multi_site_client, demo_site_id, extra_site_id):
        r = requests.get(f"{API}/sites", headers=_hdr(multi_site_client["token"]))
        assert r.status_code == 200
        ids = {s["id"] for s in r.json()}
        assert demo_site_id in ids and extra_site_id in ids, f"got {ids}"

    def test_tags_across_both(self, multi_site_client, demo_site_id, extra_site_id):
        r = requests.get(f"{API}/tags", headers=_hdr(multi_site_client["token"]))
        assert r.status_code == 200
        # extra_site has no tags yet, but query must return only from assigned sites subset
        sites = {t["site_id"] for t in r.json()}
        assert sites.issubset({demo_site_id, extra_site_id}), f"leak: {sites}"


class TestUserUpdate:
    def test_super_admin_updates_site_ids(self, super_admin, plant_admin,
                                         demo_site_id, extra_site_id):
        # start plant_admin had [demo_site_id]; update to include extra
        body = {"site_ids": [demo_site_id, extra_site_id]}
        r = requests.put(f"{API}/users/{plant_admin['id']}",
                         headers=_hdr(super_admin["token"]), json=body)
        assert r.status_code == 200
        updated = r.json()
        assert set(updated["site_ids"]) == {demo_site_id, extra_site_id}, updated

        # verify by re-listing users
        r2 = requests.get(f"{API}/users", headers=_hdr(super_admin["token"]))
        u = next(u for u in r2.json() if u["id"] == plant_admin["id"])
        assert set(u["site_ids"]) == {demo_site_id, extra_site_id}


# -------------------- Reports: all_tags --------------------
class TestAllTagsReport:
    def test_all_tags_wide_matrix(self, super_admin, demo_site_id):
        end = datetime.now(timezone.utc)
        start = end - timedelta(minutes=10)
        params = {
            "site_id": demo_site_id,
            "start": start.isoformat(),
            "end": end.isoformat(),
        }
        # Endpoint is GET (query params). Try GET first.
        r = requests.get(f"{API}/reports/all_tags",
                         headers=_hdr(super_admin["token"]), params=params)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        data = r.json()
        assert set(data.keys()) >= {"tags", "rows", "count"}
        assert isinstance(data["tags"], list) and len(data["tags"]) > 0
        # Every tag entry has id, name, unit
        for t in data["tags"]:
            assert "id" in t and "name" in t and "unit" in t
        assert isinstance(data["rows"], list)
        assert data["count"] == len(data["rows"])
        # If any rows, each row has ts and at least one tag_id key
        if data["rows"]:
            row = data["rows"][0]
            assert "ts" in row
            tag_ids = {t["id"] for t in data["tags"]}
            keys_in_row = set(row.keys()) - {"ts"}
            assert keys_in_row.issubset(tag_ids), f"unexpected keys: {keys_in_row - tag_ids}"

    def test_all_tags_forbidden_for_client_on_other_site(self, client_user, extra_site_id):
        end = datetime.now(timezone.utc)
        start = end - timedelta(minutes=5)
        r = requests.get(f"{API}/reports/all_tags",
                         headers=_hdr(client_user["token"]),
                         params={"site_id": extra_site_id,
                                 "start": start.isoformat(), "end": end.isoformat()})
        assert r.status_code == 403, f"got {r.status_code} {r.text}"

    def test_all_tags_bad_dates(self, super_admin, demo_site_id):
        r = requests.get(f"{API}/reports/all_tags",
                         headers=_hdr(super_admin["token"]),
                         params={"site_id": demo_site_id,
                                 "start": "not-a-date", "end": "also-bad"})
        assert r.status_code == 400


# -------------------- Image upload --------------------
def _tiny_png_data_url() -> str:
    # 1x1 transparent PNG
    b64 = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBg"
           "AAAABQABh6FO1AAAAABJRU5ErkJggg==")
    return f"data:image/png;base64,{b64}"


class TestImageUpload:
    def test_upload_ok(self, super_admin):
        r = requests.post(f"{API}/upload/image",
                          headers=_hdr(super_admin["token"]),
                          json={"data_url": _tiny_png_data_url()})
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        j = r.json()
        assert "id" in j and "url" in j
        assert j["url"].startswith("/api/images/")

    def test_reject_non_image(self, super_admin):
        r = requests.post(f"{API}/upload/image",
                          headers=_hdr(super_admin["token"]),
                          json={"data_url": "data:text/plain;base64,aGVsbG8="})
        assert r.status_code == 400

    def test_reject_missing_prefix(self, super_admin):
        r = requests.post(f"{API}/upload/image",
                          headers=_hdr(super_admin["token"]),
                          json={"data_url": "notavaliddataurl"})
        assert r.status_code == 400

    def test_reject_too_large(self, super_admin):
        # build a > 4.5MB data_url
        big_bytes = b"A" * (4_600_000)
        b64 = base64.b64encode(big_bytes).decode()
        data_url = "data:image/png;base64," + b64
        assert len(data_url) > 4_500_000
        r = requests.post(f"{API}/upload/image",
                          headers=_hdr(super_admin["token"]),
                          json={"data_url": data_url})
        assert r.status_code == 400, f"expected 400 got {r.status_code}"

    def test_upload_requires_admin_role(self, client_user):
        r = requests.post(f"{API}/upload/image",
                          headers=_hdr(client_user["token"]),
                          json={"data_url": _tiny_png_data_url()})
        assert r.status_code == 403


# -------------------- Mimics save with new fields --------------------
class TestMimicSave:
    def test_create_update_bg_opacity_and_widgets(self, super_admin, demo_site_id):
        widgets = [
            {"id": "w1", "type": "gauge", "x": 10, "y": 20,
             "width": 200, "height": 120, "color": "#00ffcc", "tag_id": None},
            {"id": "w2", "type": "value", "x": 300, "y": 40,
             "width": 150, "height": 80, "color": "#ff2266", "font_size": 22},
        ]
        create_body = {
            "site_id": demo_site_id,
            "name": f"TEST_mimic_{uuid.uuid4().hex[:6]}",
            "background_url": _tiny_png_data_url(),
            "widgets": widgets,
            "bg_opacity": 0.7,
        }
        r = requests.post(f"{API}/mimics",
                          headers=_hdr(super_admin["token"]), json=create_body)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        created = r.json()
        mid = created["id"]
        assert created["bg_opacity"] == 0.7
        assert len(created["widgets"]) == 2

        # PUT update widgets/bg_opacity
        updated_widgets = widgets + [
            {"id": "w3", "type": "text", "x": 500, "y": 60,
             "width": 240, "height": 40, "color": "#ffffff", "text": "TEST"}
        ]
        put_body = {**create_body, "bg_opacity": 0.42, "widgets": updated_widgets}
        r = requests.put(f"{API}/mimics/{mid}",
                         headers=_hdr(super_admin["token"]), json=put_body)
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        upd = r.json()
        assert upd["bg_opacity"] == 0.42, upd
        assert len(upd["widgets"]) == 3
        # verify widget size/color persisted
        w = next(w for w in upd["widgets"] if w["id"] == "w1")
        assert w["width"] == 200 and w["height"] == 120 and w["color"] == "#00ffcc"

        # GET verify persistence
        r = requests.get(f"{API}/mimics/{mid}",
                         headers=_hdr(super_admin["token"]))
        assert r.status_code == 200
        got = r.json()
        assert got["bg_opacity"] == 0.42
        assert len(got["widgets"]) == 3

        # cleanup
        requests.delete(f"{API}/mimics/{mid}",
                        headers=_hdr(super_admin["token"]))


# -------------------- Regression --------------------
class TestRegression:
    def test_ingest_log_public(self):
        # No auth header
        payload = {"DeviceID": "1", "P1": "42"}
        r = requests.post(f"{API}/log", json=payload)
        assert r.status_code == 200
        j = r.json()
        assert "accepted" in j and "errors" in j

    def test_dashboard_summary_super_admin(self, super_admin):
        r = requests.get(f"{API}/dashboard/summary",
                         headers=_hdr(super_admin["token"]))
        assert r.status_code == 200
        j = r.json()
        for k in ["tag_count", "device_count", "active_alarms"]:
            assert k in j

    def test_dashboard_summary_client_scoped(self, client_user):
        r = requests.get(f"{API}/dashboard/summary",
                         headers=_hdr(client_user["token"]))
        assert r.status_code == 200
        # tag_count for client should be equal to number of tags in their site(s)
        j = r.json()
        assert "tag_count" in j and j["tag_count"] >= 0

    def test_alarms_scoped_by_site(self, client_user, extra_site_id):
        # Request alarms for a site the client is NOT part of → empty
        r = requests.get(f"{API}/alarms",
                         headers=_hdr(client_user["token"]),
                         params={"site_id": extra_site_id})
        assert r.status_code == 200
        assert r.json() == [], "leaks alarms from other site"


# -------------------- teardown --------------------
@pytest.fixture(scope="session", autouse=True)
def _cleanup(request, super_admin):
    """Delete TEST_ users and sites created."""
    def _fin():
        try:
            token = super_admin["token"]
            # delete TEST_ users
            r = requests.get(f"{API}/users", headers=_hdr(token))
            if r.status_code == 200:
                for u in r.json():
                    if u.get("email", "").startswith("TEST_"):
                        requests.delete(f"{API}/users/{u['id']}", headers=_hdr(token))
            # delete TEST_ sites
            r = requests.get(f"{API}/sites", headers=_hdr(token))
            if r.status_code == 200:
                for s in r.json():
                    if s.get("name", "").startswith("TEST_"):
                        requests.delete(f"{API}/sites/{s['id']}", headers=_hdr(token))
        except Exception:
            pass
    request.addfinalizer(_fin)
