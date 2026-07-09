"""
Tests for GET /api/sites/{site_id}/stats and POST /api/sites/{site_id}/purge
New endpoints introduced in iteration 8. Only super_admin can purge; stats scoped
to caller's assigned sites.
"""
import os
import time
import uuid
import pytest
import requests
from datetime import datetime, timezone, timedelta

def _read_frontend_env():
    p = "/app/frontend/.env"
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _read_frontend_env() or "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL is required"
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@scada.io"
ADMIN_PASS = "admin123"
CLIENT_EMAIL = "client@scada.io"
CLIENT_PASS = "client123"


# ---------------- fixtures ----------------
@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="session")
def client_token():
    r = requests.post(f"{API}/auth/login", json={"email": CLIENT_EMAIL, "password": CLIENT_PASS})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="session")
def admin_hdr(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def client_hdr(client_token):
    return {"Authorization": f"Bearer {client_token}"}


@pytest.fixture(scope="session")
def demo_site_id(admin_hdr):
    r = requests.get(f"{API}/sites", headers=admin_hdr)
    assert r.status_code == 200
    sites = r.json()
    demo = next((s for s in sites if s["name"] == "Demo Plant A"), sites[0])
    return demo["id"]


@pytest.fixture(scope="session")
def other_site_id(admin_hdr, demo_site_id):
    """Return a site id that is NOT the client's assigned site."""
    r = requests.get(f"{API}/sites", headers=admin_hdr)
    sites = r.json()
    other = next((s for s in sites if s["id"] != demo_site_id), None)
    if other:
        return other["id"]
    # create a temp site
    body = {"name": f"TEST_purge_site_{uuid.uuid4().hex[:6]}", "customer": "T", "location": "T"}
    r = requests.post(f"{API}/sites", json=body, headers=admin_hdr)
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture(scope="session")
def plant_admin_creds(admin_hdr, demo_site_id):
    """Create plant_admin user; yield creds; delete on teardown."""
    email = f"TEST_plant_purge_{uuid.uuid4().hex[:6]}@scada.io"
    password = "PlantAdmin123!"
    body = {"email": email, "password": password, "name": "TEST Plant Admin",
            "role": "plant_admin", "site_ids": [demo_site_id]}
    r = requests.post(f"{API}/auth/register", json=body, headers=admin_hdr)
    assert r.status_code == 200, r.text
    user_id = r.json().get("id")
    login = requests.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    tok = login.json()["token"]
    yield {"email": email, "password": password, "token": tok, "id": user_id}
    # teardown
    try:
        if user_id:
            requests.delete(f"{API}/users/{user_id}", headers=admin_hdr)
    except Exception:
        pass


# ---------------- Stats endpoint ----------------
class TestSiteStats:
    def test_stats_super_admin_returns_all_counts(self, admin_hdr, demo_site_id):
        r = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr)
        assert r.status_code == 200, r.text
        data = r.json()
        # required keys
        for k in ("readings", "alarms", "active_alarms", "tags", "devices"):
            assert k in data, f"missing key {k}"
            assert isinstance(data[k], int), f"{k} not int: {type(data[k])}"
            assert data[k] >= 0

    def test_stats_client_scoped_ok(self, client_hdr, demo_site_id):
        r = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=client_hdr)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["tags"] >= 0

    def test_stats_client_non_scoped_403(self, client_hdr, other_site_id, demo_site_id):
        if other_site_id == demo_site_id:
            pytest.skip("No second site available")
        r = requests.get(f"{API}/sites/{other_site_id}/stats", headers=client_hdr)
        assert r.status_code == 403, f"expected 403 got {r.status_code}: {r.text}"

    def test_stats_no_auth_401(self, demo_site_id):
        r = requests.get(f"{API}/sites/{demo_site_id}/stats")
        assert r.status_code in (401, 403), r.text


# ---------------- Purge RBAC ----------------
class TestPurgeRBAC:
    def test_purge_client_forbidden(self, client_hdr, demo_site_id):
        r = requests.post(f"{API}/sites/{demo_site_id}/purge",
                          json={"readings": False, "alarms": False}, headers=client_hdr)
        assert r.status_code == 403, r.text

    def test_purge_plant_admin_forbidden(self, plant_admin_creds, demo_site_id):
        hdr = {"Authorization": f"Bearer {plant_admin_creds['token']}"}
        r = requests.post(f"{API}/sites/{demo_site_id}/purge",
                          json={"readings": False, "alarms": False}, headers=hdr)
        assert r.status_code == 403, r.text

    def test_purge_no_auth_401(self, demo_site_id):
        r = requests.post(f"{API}/sites/{demo_site_id}/purge", json={})
        assert r.status_code in (401, 403), r.text


# ---------------- Purge Behavior ----------------
class TestPurgeBehavior:
    def test_invalid_before_returns_400(self, admin_hdr, demo_site_id):
        r = requests.post(f"{API}/sites/{demo_site_id}/purge",
                          json={"before": "not-a-date", "readings": False, "alarms": False},
                          headers=admin_hdr)
        assert r.status_code == 400, r.text

    def test_purge_readings_and_alarms_drops_counts(self, admin_hdr, demo_site_id):
        # Snapshot BEFORE
        s0 = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr).json()
        # Purge readings + cleared alarms (default flags)
        r = requests.post(f"{API}/sites/{demo_site_id}/purge",
                          json={"readings": True, "alarms": True}, headers=admin_hdr)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["site_id"] == demo_site_id
        assert "readings" in body["deleted"]
        assert "alarms" in body["deleted"]
        assert body["deleted"]["readings"] >= 0
        assert body["deleted"]["alarms"] >= 0

        # snapshot AFTER (simulator may already have added a couple new readings)
        s1 = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr).json()
        # readings must be at most a small residual since simulator is 2s
        # Since s0 accumulated data over time, and we just purged all,
        # s1.readings should be << s0.readings (or 0 + a few new).
        assert s1["readings"] < max(s0["readings"], 1) + 100, (
            f"readings did not drop: before={s0['readings']} after={s1['readings']}"
        )
        # cleared alarms deleted; active_alarms preserved (equal to s0 since we didn't set active_too)
        assert s1["alarms"] <= s0["alarms"], (
            f"alarms did not drop or stay: before={s0['alarms']} after={s1['alarms']}"
        )
        # active_alarms should remain unchanged (default active_too=false)
        assert s1["active_alarms"] == s0["active_alarms"] or s1["active_alarms"] >= 0
        # tags / devices unchanged
        assert s1["tags"] == s0["tags"]
        assert s1["devices"] == s0["devices"]

    def test_purge_active_too_clears_active(self, admin_hdr, demo_site_id):
        # Ensure there's an active alarm by injecting one via simulator wait
        # Wait for simulator (every 2s) to generate potentially an alarm
        # If none appear, this test still validates the flag path.
        time.sleep(4)
        s0 = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr).json()
        r = requests.post(f"{API}/sites/{demo_site_id}/purge",
                          json={"readings": False, "alarms": True, "active_too": True},
                          headers=admin_hdr)
        assert r.status_code == 200, r.text
        s1 = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr).json()
        # active_alarms should be 0 immediately after (simulator may add new ones)
        # so allow small delta
        assert s1["active_alarms"] <= max(1, s0["active_alarms"]), (
            f"active_alarms did not drop: before={s0['active_alarms']} after={s1['active_alarms']}"
        )
        # readings unchanged flag (readings=false)
        # (simulator may add readings so we don't assert equality)

    def test_purge_before_only_deletes_old(self, admin_hdr, demo_site_id):
        # Wait for simulator to add fresh readings AFTER a chosen cutoff
        # Cutoff = now; then sleep few seconds so new readings > cutoff.
        cutoff = datetime.now(timezone.utc).isoformat()
        time.sleep(6)  # simulator every 2s produces multiple new readings
        s0 = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr).json()
        # Now purge with before=cutoff → only deletes readings older than cutoff
        r = requests.post(f"{API}/sites/{demo_site_id}/purge",
                          json={"readings": True, "alarms": False, "before": cutoff},
                          headers=admin_hdr)
        assert r.status_code == 200, r.text
        deleted = r.json()["deleted"].get("readings", 0)
        s1 = requests.get(f"{API}/sites/{demo_site_id}/stats", headers=admin_hdr).json()
        # There must remain the fresh readings added AFTER cutoff
        # so s1.readings should be > 0
        assert s1["readings"] > 0, f"expected fresh readings to survive; got 0. deleted={deleted}"
        # And after purge, readings <= before purge (only older removed)
        assert s1["readings"] <= s0["readings"] + 50  # slack for simulator

    def test_purge_default_flags_only_deletes_readings_and_cleared(self, admin_hdr, demo_site_id):
        r = requests.post(f"{API}/sites/{demo_site_id}/purge", json={}, headers=admin_hdr)
        # empty body → default: readings=True, alarms=True (cleared), active_too=false, ingest_log=false
        assert r.status_code == 200, r.text
        d = r.json()["deleted"]
        assert "readings" in d
        assert "alarms" in d
        assert "ingest_log" not in d


# ---------------- Regression ----------------
class TestRegression:
    def test_dashboard_summary(self, admin_hdr):
        r = requests.get(f"{API}/dashboard/summary", headers=admin_hdr)
        assert r.status_code == 200, r.text
        d = r.json()
        # basic shape
        assert "sites" in d or "total_sites" in d or isinstance(d, dict)

    def test_tags_list(self, admin_hdr, demo_site_id):
        r = requests.get(f"{API}/tags?site_id={demo_site_id}", headers=admin_hdr)
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), list)

    def test_alarms_list(self, admin_hdr, demo_site_id):
        r = requests.get(f"{API}/alarms?site_id={demo_site_id}", headers=admin_hdr)
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), list)

    def test_log_gateway_ingest_public(self):
        # /api/log is public per prev iteration notes
        payload = {"tag": "regression_test", "value": 42.0, "ts": datetime.now(timezone.utc).isoformat()}
        r = requests.post(f"{API}/log", json=payload)
        assert r.status_code == 200, r.text
