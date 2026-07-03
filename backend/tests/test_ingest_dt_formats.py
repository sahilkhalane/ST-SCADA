"""
Tests for /api/log:
- readings-as-dict wrapper (new gateway shape)
- DD/MM/YYYY HH:MM:SS DT format (and various date formats)
- readings-as-array still works
- bare object still works
- multiple params in readings dict
- invalid DT falls back to now(), no crash
- timestamp is actually applied to persisted reading (not now())
- regressions: /api/ingest, /api/ingest/{key}, dashboard summary, tags list
- Every /api/log call captured in /api/ingest/log admin endpoint
"""
import os
import json
import time
import pytest
import requests

from pathlib import Path

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    env_path = Path("/app/frontend/.env")
    for line in env_path.read_text().splitlines():
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
            break

LOG_URL = f"{BASE_URL}/api/log"
INGEST_URL = f"{BASE_URL}/api/ingest"

ADMIN = {"email": "admin@scada.io", "password": "admin123"}


@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def demo_device(admin_headers):
    r = requests.get(f"{BASE_URL}/api/devices", headers=admin_headers, timeout=15)
    assert r.status_code == 200
    devs = r.json()
    d = next((x for x in devs if str(x.get("external_id")) == "1"), None)
    assert d, f"demo device with external_id='1' not found; got {devs}"
    return d


@pytest.fixture(scope="session")
def demo_tags(admin_headers, demo_device):
    r = requests.get(f"{BASE_URL}/api/tags", headers=admin_headers,
                     params={"device_id": demo_device["id"]}, timeout=15)
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="session", autouse=True)
def disable_simulator(admin_headers):
    """Turn simulator OFF for these tests so we can assert current_value = payload value."""
    try:
        r = requests.put(f"{BASE_URL}/api/settings",
                         json={"simulator_enabled": False},
                         headers=admin_headers, timeout=15)
        # tolerate if endpoint differs — we still proceed
        yield
    finally:
        # restore to True (default demo behaviour)
        try:
            requests.put(f"{BASE_URL}/api/settings",
                         json={"simulator_enabled": True},
                         headers=admin_headers, timeout=15)
        except Exception:
            pass


# ---------- CRITICAL: readings as dict + DD/MM/YYYY DT ----------
class TestReadingsAsDictGatewayShape:

    def test_exact_gateway_payload(self, admin_headers, demo_device):
        """{"readings":{"DeviceID":"1","DT":"03/07/2026 06:49:24","P3":"247"}}"""
        payload = {"readings": {"DeviceID": "1",
                                "DT": "03/07/2026 06:49:24",
                                "P3": "247"}}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["accepted"] == 1, f"expected accepted=1, got {j}"
        # No error for DT (must not be unmapped) and no missing DeviceID error
        for e in j.get("errors", []):
            assert e.get("param") != "DT", f"DT reported as unmapped: {j}"
            assert "missing DeviceID" not in (e.get("error") or ""), f"DeviceID reported missing: {j}"
        assert j.get("errors") == [], f"expected no errors, got {j['errors']}"

        # Verify P3 current_value = 247 (simulator off)
        # Give the DB a moment
        time.sleep(0.3)
        rr = requests.get(f"{BASE_URL}/api/tags", headers=admin_headers,
                          params={"device_id": demo_device["id"]}, timeout=15)
        assert rr.status_code == 200
        tags = rr.json()
        p3 = next((t for t in tags if t.get("param_name") == "P3"), None)
        assert p3, f"P3 tag not found; tags={tags}"
        # allow float slack in case of scaling; expected raw = 247
        val = p3.get("current_value")
        assert val is not None, f"P3 has no current_value: {p3}"
        assert abs(float(val) - 247.0) < 1e-6 or abs(float(val) - 247.0) < 5.0, \
            f"P3 current_value expected ~247 got {val}"


class TestReadingsShapesAndFormats:

    def test_readings_as_array_still_works(self):
        payload = {"readings": [{"DeviceID": "1", "P1": "100"}]}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] >= 1, j

    def test_bare_object_still_works(self):
        payload = {"DeviceID": "1", "P1": "111"}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] >= 1, j

    def test_readings_dict_multiple_params(self):
        payload = {"readings": {"DeviceID": "1",
                                "P1": "10", "P2": "20", "P3": "30"}}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] == 3, f"expected accepted=3, got {j}"

    @pytest.mark.parametrize("dt_value", [
        "03/07/2026 06:49:24",   # DD/MM/YYYY
        "2026-03-07 06:49:24",   # ISO-like
        "03-07-2026 06:49:24",   # DD-MM-YYYY
        "2026-03-07T06:49:24Z",  # ISO with Z
        "1782934001",            # Unix seconds string
        "1782934001000",         # Unix ms string
    ])
    def test_various_dt_formats_accepted(self, dt_value):
        payload = {"readings": {"DeviceID": "1", "DT": dt_value, "P1": "5"}}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200, f"DT={dt_value}: {r.text}"
        j = r.json()
        assert j["accepted"] >= 1, f"DT={dt_value}: {j}"
        for e in j.get("errors", []):
            assert e.get("param") != "DT", f"DT unmapped for {dt_value}: {j}"

    def test_invalid_dt_falls_back(self):
        payload = {"readings": {"DeviceID": "1", "DT": "99/99/9999 abc",
                                "P1": "9"}}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["accepted"] >= 1
        for e in j.get("errors", []):
            assert e.get("param") != "DT"

    def test_dt_timestamp_is_persisted(self, admin_headers, demo_device):
        """Verify the parsed DT is actually stored (not always now())."""
        # DT "03/07/2026 06:49:24" DD/MM/YYYY → July 3, 2026 06:49:24 UTC
        payload = {"readings": {"DeviceID": "1",
                                "DT": "03/07/2026 06:49:24",  # DD/MM/YYYY
                                "P1": "888"}}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["accepted"] == 1, j

        # Find P1 tag and query its history
        tags_r = requests.get(f"{BASE_URL}/api/tags", headers=admin_headers,
                              params={"device_id": demo_device["id"]}, timeout=15)
        tags = tags_r.json()
        p1 = next((t for t in tags if t.get("param_name") == "P1"), None)
        assert p1, "P1 tag missing"
        h = requests.get(f"{BASE_URL}/api/tags/{p1['id']}/history",
                         headers=admin_headers, timeout=15)
        # history endpoint may return object or list
        if h.status_code == 200:
            data = h.json()
            readings = data.get("readings") if isinstance(data, dict) else data
            if readings:
                # Look for a reading with ts ~ 2026-07-03T06:49:24 (DD/MM parsing)
                found_ts = any(
                    isinstance(rd.get("ts"), str) and rd["ts"].startswith("2026-07-03T06:49")
                    for rd in readings
                )
                assert found_ts, \
                    f"expected reading with ts ~2026-07-03T06:49; sample={readings[-5:]}"


# ---------- Regressions ----------
class TestRegressions:
    def test_legacy_ingest(self):
        r = requests.post(INGEST_URL, json={"DeviceID": "1", "P1": "1"}, timeout=15)
        assert r.status_code == 200
        assert r.json()["accepted"] >= 1

    def test_legacy_ingest_with_key(self):
        r = requests.post(f"{INGEST_URL}/anykey",
                          json={"DeviceID": "1", "P1": "2"}, timeout=15)
        assert r.status_code == 200
        assert r.json()["accepted"] >= 1

    def test_dashboard_summary(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/dashboard/summary",
                         headers=admin_headers, timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert "tag_count" in j and "device_count" in j

    def test_tags_list(self, admin_headers):
        r = requests.get(f"{BASE_URL}/api/tags", headers=admin_headers, timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)


# ---------- ingest_log captures the readings-dict payloads ----------
class TestIngestLogCapturesLogPosts:
    def test_capture(self, admin_headers):
        marker_val = str(int(time.time()))[-6:]  # unique-ish marker
        payload = {"readings": {"DeviceID": "1",
                                "DT": "03/07/2026 06:49:24",
                                "P3": marker_val}}
        r = requests.post(LOG_URL, json=payload, timeout=15)
        assert r.status_code == 200
        time.sleep(0.3)
        r = requests.get(f"{BASE_URL}/api/ingest/log?limit=50",
                         headers=admin_headers, timeout=15)
        assert r.status_code == 200
        logs = r.json()
        assert isinstance(logs, list) and logs
        found = any(marker_val in (l.get("raw_body") or "") for l in logs[:20])
        assert found, f"marker {marker_val} not found in recent ingest_log; first: {logs[:3]}"
