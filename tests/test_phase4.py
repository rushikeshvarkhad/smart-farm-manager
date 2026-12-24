import datetime as dt
import pytest

from database import db
from modules import activities, farm, planner, sensors


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Fresh temporary database and temporary CSV files for every test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()

    irr = tmp_path / "irr.csv"
    irr.write_text("crop_name,interval_days,note\nSoybean,12,x\n", encoding="utf-8")
    fert = tmp_path / "fert.csv"
    fert.write_text(
        "crop_name,stage,days_after_sowing,guidance\n"
        "Soybean,Basal,0,g1\nSoybean,Top,30,g2\n", encoding="utf-8")
    monkeypatch.setattr(planner, "IRRIGATION_CSV", irr)
    monkeypatch.setattr(planner, "FERTILIZER_CSV", fert)


def make_crop(name="Soybean", sowing=dt.date(2026, 10, 1)):
    fid = farm.add_farm("Farm", "Jalna", 5.0)
    return farm.add_crop(fid, name, 2.0, sowing)


def test_add_and_list_activity():
    cid = make_crop()
    activities.add_activity(cid, "Irrigation", dt.date(2026, 10, 10), "drip 2h")
    rows = activities.list_activities(crop_id=cid)
    assert len(rows) == 1
    assert rows[0]["activity_type"] == "Irrigation"


def test_activity_validation():
    cid = make_crop()
    with pytest.raises(ValueError):
        activities.add_activity(cid, "Dancing", dt.date(2026, 10, 10))


def test_activity_needs_existing_crop():
    with pytest.raises(ValueError):
        activities.add_activity(999, "Irrigation", dt.date(2026, 10, 10))


def test_deleting_crop_removes_activities():
    cid = make_crop()
    activities.add_activity(cid, "Weeding", dt.date(2026, 10, 10))
    farm.delete_crop(cid)
    assert activities.list_activities() == []


def test_irrigation_overdue_then_upcoming():
    cid = make_crop(sowing=dt.date(2026, 10, 1))
    today = dt.date(2026, 10, 17)

    r = planner.irrigation_reminders(today=today)[0]
    assert r["basis"] == "Sowing date"
    assert r["next_due"] == "2026-10-13"
    assert r["days_left"] == -4
    assert r["status"] == "Overdue"

    activities.add_activity(cid, "Irrigation", dt.date(2026, 10, 10))
    r = planner.irrigation_reminders(today=today)[0]
    assert r["basis"] == "Work Log"
    assert r["next_due"] == "2026-10-22"
    assert r["days_left"] == 5
    assert r["status"] == "Upcoming"


def test_irrigation_unknown_crop_has_no_data():
    make_crop(name="Mango")
    r = planner.irrigation_reminders(today=dt.date(2026, 10, 17))[0]
    assert r["status"] == "No plan data"
    assert r["next_due"] is None


def test_fertilizer_schedule_and_done_count():
    cid = make_crop(sowing=dt.date(2026, 9, 1))
    today = dt.date(2026, 10, 17)

    s = planner.fertilizer_schedule(today=today)
    assert [x["stage"] for x in s] == ["Basal", "Top"]
    assert s[1]["due_date"] == "2026-10-01"
    assert [x["status"] for x in s] == ["Overdue", "Overdue"]

    activities.add_activity(cid, "Fertilizer", dt.date(2026, 9, 2))
    s = planner.fertilizer_schedule(today=today)
    assert [x["status"] for x in s] == ["Done", "Overdue"]


def test_simulated_reading_saved_and_labelled():
    value = sensors.generate_simulated_reading("SIM-1")
    assert 0 <= value <= 100
    rows = sensors.list_readings()
    assert len(rows) == 1
    assert rows[0]["source"] == "SIMULATED"
    sensors.delete_simulated_readings()
    assert sensors.list_readings() == []


def test_classify_moisture():
    assert sensors.classify(10) == "Dry"
    assert sensors.classify(45) == "OK"
    assert sensors.classify(80) == "Wet"