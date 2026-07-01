"""Tests for POST /api/ingest flexible auth (header/query/body/path)."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://realtime-systems-1.preview.emergentagent.com").rstrip("/")
API_KEY = "sk_gateway_695b81d05d9d6698b194066726ffec2a"
ADMIN_EMAIL = "admin@scada.io"
ADMIN_PASSWORD = "admin123"

# Valid payload — uses a known param mapped to device external_id=1
VALID_PAYLOAD = {"DeviceID": "1", "P1": "1305", "P2": "2004"}


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _assert_accepted(resp):
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert "accepted" in data
    assert data["accepted"] > 0, f"accepted should be > 0, got: {data}"
    # ensure api_key is not listed as unmapped param in errors
    for e in data.get("errors", []):
        assert e.get("param") not in ("api_key", "ApiKey", "apiKey"), \
            f"api_key leaked as unmapped param: {e}"


# ---------- Auth via HEADER ----------
class TestIngestHeaderAuth:
    def test_header_x_api_key_uppercase(self):
        r = requests.post(f"{BASE_URL}/api/ingest",
                          headers={"X-API-Key": API_KEY},
                          json=VALID_PAYLOAD)
        _assert_accepted(r)

    def test_header_x_api_key_lowercase(self):
        r = requests.post(f"{BASE_URL}/api/ingest",
                          headers={"x-api-key": API_KEY},
                          json=VALID_PAYLOAD)
        _assert_accepted(r)

    def test_header_wrong_key(self):
        r = requests.post(f"{BASE_URL}/api/ingest",
                          headers={"X-API-Key": "wrong"},
                          json=VALID_PAYLOAD)
        assert r.status_code == 401
        assert "Invalid API key" in r.text


# ---------- Auth via QUERY PARAM ----------
class TestIngestQueryAuth:
    def test_query_param_key(self):
        r = requests.post(f"{BASE_URL}/api/ingest",
                          params={"api_key": API_KEY},
                          json=VALID_PAYLOAD)
        _assert_accepted(r)

    def test_query_wrong_key(self):
        r = requests.post(f"{BASE_URL}/api/ingest",
                          params={"api_key": "wrong"},
                          json=VALID_PAYLOAD)
        assert r.status_code == 401


# ---------- Auth via BODY ----------
class TestIngestBodyAuth:
    def test_body_api_key(self):
        payload = {"api_key": API_KEY, **VALID_PAYLOAD}
        r = requests.post(f"{BASE_URL}/api/ingest", json=payload)
        _assert_accepted(r)

    def test_body_ApiKey(self):
        payload = {"ApiKey": API_KEY, **VALID_PAYLOAD}
        r = requests.post(f"{BASE_URL}/api/ingest", json=payload)
        _assert_accepted(r)

    def test_body_apiKey(self):
        payload = {"apiKey": API_KEY, **VALID_PAYLOAD}
        r = requests.post(f"{BASE_URL}/api/ingest", json=payload)
        _assert_accepted(r)

    def test_body_batch_with_api_key(self):
        payload = {
            "api_key": API_KEY,
            "readings": [
                {"DeviceID": "1", "P1": "1305", "P2": "2004"},
                {"DeviceID": "1", "P3": "50.5"},
            ],
        }
        r = requests.post(f"{BASE_URL}/api/ingest", json=payload)
        _assert_accepted(r)
        data = r.json()
        # api_key should not appear as a param error
        for e in data.get("errors", []):
            assert e.get("param") not in ("api_key", "ApiKey", "apiKey")

    def test_body_wrong_key(self):
        payload = {"api_key": "wrong", **VALID_PAYLOAD}
        r = requests.post(f"{BASE_URL}/api/ingest", json=payload)
        assert r.status_code == 401


# ---------- Auth via PATH PARAM ----------
class TestIngestPathAuth:
    def test_path_key(self):
        r = requests.post(f"{BASE_URL}/api/ingest/{API_KEY}", json=VALID_PAYLOAD)
        _assert_accepted(r)

    def test_path_wrong_key(self):
        r = requests.post(f"{BASE_URL}/api/ingest/wrong_key_xyz", json=VALID_PAYLOAD)
        assert r.status_code == 401


# ---------- Regression: existing protected endpoints still work ----------
class TestRegression:
    def test_dashboard_summary(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/dashboard/summary",
                         headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200, r.text

    def test_tags_list(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/tags",
                         headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert isinstance(r.json(), list)
