"""Tests for SAN TELEQUIP gateway compatibility on POST /api/ingest.

Covers:
- Exact gateway payload with 'DT' timestamp field
- Missing / wrong / form-urlencoded Content-Type tolerance
- Malformed JSON error handling
- /api/ingest/log admin-only access + logging of every attempt
- Regression: 4 auth methods still work, batch payload still works,
  dashboard summary and tags endpoints still return 200.
"""
import os
import time
import pytest
import requests

def _load_backend_url():
    v = os.environ.get("REACT_APP_BACKEND_URL", "").strip()
    if v:
        return v.rstrip("/")
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    return line.split("=", 1)[1].strip().rstrip("/")
    except Exception:
        pass
    return ""

BASE_URL = _load_backend_url()
assert BASE_URL, "REACT_APP_BACKEND_URL must be set (env or /app/frontend/.env)"

API_KEY = "sk_gateway_695b81d05d9d6698b194066726ffec2a"
ADMIN_EMAIL = "admin@scada.io"
ADMIN_PASSWORD = "admin123"
CLIENT_EMAIL = "client@scada.io"
CLIENT_PASSWORD = "client123"


# ---------- Fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def client_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": CLIENT_EMAIL, "password": CLIENT_PASSWORD})
    if r.status_code != 200:
        pytest.skip(f"client login failed: {r.status_code} {r.text}")
    return r.json()["token"]


def _assert_no_dt_error(data):
    """DT/Date/ts/timestamp fields must NOT be reported as unmapped params."""
    for e in data.get("errors", []):
        p = e.get("param")
        assert p not in ("DT", "Date", "ts", "timestamp"), \
            f"timestamp field '{p}' leaked as unmapped param: {e}"


# ================= GATEWAY PAYLOAD TESTS =================
class TestGatewayPayload:
    def test_exact_gateway_payload_with_dt(self):
        """Exact SAN TELEQUIP payload + Content-Type: application/json + header key."""
        payload = {"DeviceID": "1", "DT": "1782934001", "P1": "256"}
        r = requests.post(
            f"{BASE_URL}/api/ingest",
            headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
            data=__import__("json").dumps(payload),
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text}"
        data = r.json()
        assert data["accepted"] >= 1, f"expected accepted>=1: {data}"
        _assert_no_dt_error(data)

    def test_no_content_type_query_key(self):
        """No Content-Type header, api_key via query string."""
        body = '{"DeviceID":"1","DT":"1782934001","P1":"512"}'
        # requests.post without json= and without headers won't set Content-Type
        r = requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            data=body,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text}"
        data = r.json()
        assert data["accepted"] >= 1, f"expected accepted>=1: {data}"
        _assert_no_dt_error(data)

    def test_content_type_text_plain(self):
        """Content-Type: text/plain — server should still parse JSON body."""
        body = '{"DeviceID":"1","DT":"1782934001","P1":"768"}'
        r = requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            headers={"Content-Type": "text/plain"},
            data=body,
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text}"
        data = r.json()
        assert data["accepted"] >= 1, f"expected accepted>=1: {data}"
        _assert_no_dt_error(data)

    def test_content_type_form_urlencoded(self):
        """Form-encoded body — should succeed or fail gracefully (not 422/500)."""
        r = requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data="DeviceID=1&P1=100",
        )
        assert r.status_code not in (422, 500), \
            f"should not return 422/500 for form data, got {r.status_code}: {r.text}"
        # Prefer 200 with acceptance
        if r.status_code == 200:
            data = r.json()
            # server may accept it as form-encoded
            assert "accepted" in data

    def test_malformed_json_returns_400(self):
        """Malformed JSON body → 400 with 'invalid JSON body'."""
        r = requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            headers={"Content-Type": "application/json"},
            data='{"DeviceID":"1", "P1": ',  # truncated
        )
        assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text}"
        detail = r.json().get("detail", "")
        assert "invalid JSON" in detail or "cannot parse" in detail, \
            f"expected invalid JSON body message, got: {detail}"


# ================= INGEST LOG TESTS =================
class TestIngestLog:
    def test_admin_can_read_log(self, admin_token):
        # Fire a request first to ensure at least one row
        requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            headers={"Content-Type": "application/json"},
            json={"DeviceID": "1", "DT": "1782934001", "P1": "42"},
        )
        time.sleep(0.5)
        r = requests.get(
            f"{BASE_URL}/api/ingest/log?limit=20",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200, f"got {r.status_code}: {r.text}"
        logs = r.json()
        assert isinstance(logs, list), f"expected list, got: {type(logs)}"
        assert len(logs) > 0, "expected at least one log row"
        first = logs[0]
        for f in ("status", "ip", "content_type", "raw_body", "accepted", "errors"):
            assert f in first, f"missing field '{f}' in log row: {first}"

    def test_client_cannot_read_log(self, client_token):
        r = requests.get(
            f"{BASE_URL}/api/ingest/log",
            headers={"Authorization": f"Bearer {client_token}"},
        )
        assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"

    def test_log_captures_failed_requests(self, admin_token):
        # Send a request that will fail (malformed JSON)
        marker_body = '{"DeviceID":"1", "MARKER_%d": ' % int(time.time())
        requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            headers={"Content-Type": "application/json"},
            data=marker_body,
        )
        time.sleep(0.5)
        r = requests.get(
            f"{BASE_URL}/api/ingest/log?limit=50",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200
        logs = r.json()
        # Look for a failed status (400) row with our marker
        matched = [l for l in logs if l.get("status") == 400 and "MARKER_" in (l.get("raw_body") or "")]
        assert matched, f"failed request not found in log; recent rows: {logs[:3]}"


# ================= REGRESSION =================
class TestRegression:
    def test_auth_header(self):
        r = requests.post(
            f"{BASE_URL}/api/ingest",
            headers={"X-API-Key": API_KEY},
            json={"DeviceID": "1", "P1": "111"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["accepted"] >= 1

    def test_auth_query(self):
        r = requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            json={"DeviceID": "1", "P1": "112"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["accepted"] >= 1

    def test_auth_path(self):
        r = requests.post(
            f"{BASE_URL}/api/ingest/{API_KEY}",
            json={"DeviceID": "1", "P1": "113"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["accepted"] >= 1

    def test_auth_body(self):
        r = requests.post(
            f"{BASE_URL}/api/ingest",
            json={"api_key": API_KEY, "DeviceID": "1", "P1": "114"},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["accepted"] >= 1
        for e in data.get("errors", []):
            assert e.get("param") not in ("api_key", "ApiKey", "apiKey"), \
                f"api_key leaked as unmapped: {e}"

    def test_batch_payload(self):
        r = requests.post(
            f"{BASE_URL}/api/ingest?api_key={API_KEY}",
            json={"readings": [
                {"DeviceID": "1", "DT": "1782934001", "P1": "10"},
                {"DeviceID": "1", "DT": "1782934002", "P2": "20"},
            ]},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["accepted"] >= 1, f"batch accepted should be >=1: {data}"
        _assert_no_dt_error(data)

    def test_dashboard_summary(self, admin_token):
        r = requests.get(
            f"{BASE_URL}/api/dashboard/summary",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200, r.text

    def test_tags_list(self, admin_token):
        r = requests.get(
            f"{BASE_URL}/api/tags",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 200, r.text
