import datetime as dt
import pytest
from fastapi.testclient import TestClient

from api import sensor_api
from database import db
from modules import sensors


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Fresh temporary database for every test (real farm.db is untouched)."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def test_raw_to_percent():
    assert sensors.raw_to_percent(3000, 3000, 1200) == 0.0
    assert sensors.raw_to_percent(1200, 3000, 1200) == 100.0
    assert sensors.raw_to_percent(2100, 3000, 1200) == 50.0
    assert sensors.raw_to_percent(4000, 3000, 1200) == 0.0      # clamped
    assert sensors.raw_to_percent(500, 3000, 1200) == 100.0     # clamped


def test_calibration_validation():
    with pytest.raises(ValueError):
        sensors.set_calibration("S1", 1000, 2000)   # dry must be > wet
    with pytest.raises(ValueError):
        sensors.set_calibration("S1", 3000, 3000)
    with pytest.raises(ValueError):
        sensors.set_calibration("S1", 5000, 1000)   # out of ADC range


def test_uncalibrated_reading_has_no_percent():
    sensors.save_real_reading("S1", 2000)
    row = sensors.list_real_readings()[0]
    assert row["source"] == "REAL"
    assert row["raw_value"] == 2000
    assert row["moisture_percent"] is None


def test_calibrated_reading_has_percent():
    sensors.set_calibration("S1", 3000, 1200)
    sensors.save_real_reading("S1", 2100)
    assert sensors.list_real_readings()[0]["moisture_percent"] == 50.0
    assert sensors.get_calibration("S1")["dry_raw"] == 3000


def test_invalid_raw_rejected():
    for bad in (-1, 5000, "abc", None):
        with pytest.raises(ValueError):
            sensors.save_real_reading("S1", bad)
    with pytest.raises(ValueError):
        sensors.save_real_reading("", 100)


def test_delete_real_readings_by_sensor():
    sensors.save_real_reading("S1", 1000)
    sensors.save_real_reading("S2", 1500)
    assert sensors.delete_real_readings("S1") == 1
    left = sensors.list_real_readings()
    assert len(left) == 1 and left[0]["sensor_id"] == "S2"


def test_minutes_since():
    now = dt.datetime(2026, 10, 19, 10, 30, tzinfo=dt.timezone.utc)
    assert sensors.minutes_since("2026-10-19 10:00:00", now=now) == 30.0


def test_api_requires_key():
    client = TestClient(sensor_api.app)
    r = client.post("/api/readings", json={"sensor_id": "S1", "raw_value": 2000})
    assert r.status_code == 401
    assert sensors.list_real_readings() == []


def test_api_saves_reading():
    client = TestClient(sensor_api.app)
    r = client.post("/api/readings",
                    json={"sensor_id": "S1", "raw_value": 2000},
                    headers={"X-API-Key": sensor_api.API_KEY})
    assert r.status_code == 200
    assert sensors.list_real_readings()[0]["raw_value"] == 2000


def test_api_rejects_bad_value():
    client = TestClient(sensor_api.app)
    r = client.post("/api/readings",
                    json={"sensor_id": "S1", "raw_value": 99999},
                    headers={"X-API-Key": sensor_api.API_KEY})
    assert r.status_code == 422
    assert sensors.list_real_readings() == []