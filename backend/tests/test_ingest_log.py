"""
Tests for the new no-auth POST /api/log gateway endpoint.
Also verifies backward compatibility for /api/ingest and /api/ingest/{key}
now that auth has been removed.
"""
import os
import json
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # Fallback to frontend .env
    from pathlib import Path
    env_path = Path("/app/frontend/.env")
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break

LOG_URL = f"{BASE_URL}/api/log"
INGEST_URL = f"{BASE_URL}/api/ingest"

ADMIN_EMAIL = "admin@scada.io"
ADMIN_PASSWORD = "admin123"
CLIENT_EMAIL = "client@scada.io"
CLIENT_PASSWORD = "client123"


@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
                      timeout=15)
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="session")
def client_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": CLIENT_EMAIL, "password": CLIENT_PASSWORD},
                      timeout=15)
    assert r.status_code == 200
    return r.json()["token"]


# ---------- /api/log core cases ----------
class TestLogEndpointNoAuth:
    """POST /api/log must accept plain JSON with zero auth headers."""

    def test_gateway_payload_no_headers_no_auth(self):
        """Exact scenario from problem statement: raw JSON body, no Content-Type, no auth."""
        # requests always sets some Content-Length; we send raw data w/ no CT
        s = requests.Session()
        body = '{"DeviceID":"1","DT":"1782934001","P1":"256"}'
        # explicitly avoid Content-Type — pass data= with no headers
        r = s.post(LOG_URL, data=body, timeout=15)
        assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
        j = r.json()
        assert j["accepted"] >= 1, f"accepted should be >=1, got {j}"
        # DT should NOT be reported as unmapped
        for e in j.get("errors", []):
            assert e.get("param") != "DT", f"DT reported as unmapped: {j}"

    def test_with_application_json_content_type(self):
        payload = {"DeviceID": "1", "DT": "1782934001", "P1": "128"}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] >= 1
        assert not any(e.get("param") == "DT" for e in j.get("errors", []))

    def test_with_text_plain_content_type(self):
        body = json.dumps({"DeviceID": "1", "P1": "77"})
        r = requests.post(LOG_URL, data=body,
                          headers={"Content-Type": "text/plain"}, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] >= 1

    def test_batch_payload(self):
        payload = {"readings": [
            {"DeviceID": "1", "P1": "100"},
            {"DeviceID": "2", "P1": "50"},  # different device, may or may not have P1 tag
        ]}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] >= 1, f"batch: {j}"

    def test_malformed_json_returns_400(self):
        r = requests.post(LOG_URL, data="garbage",
                          headers={"Content-Type": "application/json"}, timeout=15)
        assert r.status_code == 400
        j = r.json()
        assert "invalid JSON body" in (j.get("detail") or "")

    def test_unknown_device_returns_200_with_error(self):
        payload = {"DeviceID": "ZZZ", "P1": "5"}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] == 0
        errs = j.get("errors", [])
        assert any("device not registered" in (e.get("error") or "") for e in errs), \
            f"expected 'device not registered' in errors: {errs}"


# ---------- Legacy paths still work w/o auth ----------
class TestLegacyIngestNoAuth:
    def test_legacy_ingest_no_auth(self):
        r = requests.post(INGEST_URL, json={"DeviceID": "1", "P1": "1"}, timeout=15)
        assert r.status_code == 200, f"legacy /api/ingest: {r.status_code} {r.text}"
        j = r.json()
        assert "accepted" in j

    def test_legacy_ingest_with_key_path(self):
        r = requests.post(f"{INGEST_URL}/anything",
                          json={"DeviceID": "1", "P1": "2"}, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert "accepted" in j


# ---------- Admin info + log endpoints ----------
class TestAdminInfoAndLog:
    def test_ingest_info(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/ingest/info",
                         headers={"Authorization": f"Bearer {admin_token}"}, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j.get("endpoint") == "/api/log", f"endpoint={j.get('endpoint')}"
        assert j.get("auth_required") is False
        assert "api_key" not in j, f"api_key should not be exposed: {j}"

    def test_ingest_log_captures_log_posts(self, admin_token):
        # Fire a fresh request first
        marker_payload = {"DeviceID": "1", "P1": "42", "DT": "1782934099"}
        requests.post(LOG_URL, json=marker_payload, timeout=15)

        r = requests.get(f"{BASE_URL}/api/ingest/log?limit=20",
                         headers={"Authorization": f"Bearer {admin_token}"}, timeout=15)
        assert r.status_code == 200
        logs = r.json()
        assert isinstance(logs, list) and len(logs) > 0
        # Most-recent entries should include one with our marker
        found = any('"P1":"42"' in (l.get("raw_body") or "") or
                    '"P1": "42"' in (l.get("raw_body") or "") for l in logs[:10])
        assert found, f"marker not found in recent logs; first: {logs[:2]}"

    def test_ingest_log_forbidden_for_client(self, client_token):
        r = requests.get(f"{BASE_URL}/api/ingest/log",
                         headers={"Authorization": f"Bearer {client_token}"}, timeout=15)
        assert r.status_code == 403


# ---------- Regressions ----------
class TestRegressions:
    def test_dashboard_summary(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/dashboard/summary",
                         headers={"Authorization": f"Bearer {admin_token}"}, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert "tag_count" in j and "device_count" in j

    def test_tags_list(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/tags",
                         headers={"Authorization": f"Bearer {admin_token}"}, timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_login_still_works(self):
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
        assert r.status_code == 200
        assert "token" in r.json()

    def test_auth_me_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", timeout=15)
        assert r.status_code == 401

    def test_auth_me_with_token(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/auth/me",
                         headers={"Authorization": f"Bearer {admin_token}"}, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j.get("email") == ADMIN_EMAIL
