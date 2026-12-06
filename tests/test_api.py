import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))

from fastapi.testclient import TestClient


def test_owner_enrollment_manual_checkin_and_revocation(tmp_path, monkeypatch):
    import app.main as api

    monkeypatch.setattr(api, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(api, "ADMIN_KEY", "test-admin-secret")
    monkeypatch.setattr(api, "ENROLLMENT_CODE", "test-enroll-code")

    with TestClient(api.app) as client:
        enrolled = client.post(
            "/api/v1/devices/enroll",
            json={
                "enrollment_code": "test-enroll-code",
                "label": "Test handset",
                "model": "Android test device",
            },
        )
        assert enrolled.status_code == 201
        credentials = enrolled.json()
        device_id = credentials["device_id"]
        device_token = credentials["device_token"]

        checkin = client.post(
            "/api/v1/devices/heartbeat",
            headers={"X-Chrono-Device-Token": device_token},
            json={"battery_percent": 76},
        )
        assert checkin.status_code == 200
        assert checkin.json()["status"] == "accepted"

        listing = client.get(
            "/api/v1/admin/devices",
            headers={"X-Chrono-Admin-Key": "test-admin-secret"},
        )
        assert listing.status_code == 200
        assert listing.json()[0]["id"] == device_id
        assert listing.json()[0]["battery_percent"] == 76

        revoked = client.post(
            f"/api/v1/admin/devices/{device_id}/revoke",
            headers={"X-Chrono-Admin-Key": "test-admin-secret"},
        )
        assert revoked.status_code == 200

        rejected = client.post(
            "/api/v1/devices/heartbeat",
            headers={"X-Chrono-Device-Token": device_token},
            json={"battery_percent": 75},
        )
        assert rejected.status_code == 401


def test_wrong_enrollment_code_is_rejected(tmp_path, monkeypatch):
    import app.main as api

    monkeypatch.setattr(api, "DB_PATH", tmp_path / "wrong-code.db")
    monkeypatch.setattr(api, "ENROLLMENT_CODE", "correct-code")

    with TestClient(api.app) as client:
        response = client.post(
            "/api/v1/devices/enroll",
            json={
                "enrollment_code": "wrong-code",
                "label": "Test handset",
                "model": "Android test device",
            },
        )
        assert response.status_code == 403
