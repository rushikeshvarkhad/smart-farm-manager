import datetime as dt
import pytest

from database import db
from modules import farm


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Use a fresh temporary database for every test (real farm.db is untouched)."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def test_add_and_list_farm():
    fid = farm.add_farm("Main Farm", "Jalna", 5.0, "Black soil", "Well")
    farms = farm.list_farms()
    assert len(farms) == 1
    assert farms[0]["id"] == fid
    assert farms[0]["area_acres"] == 5.0


def test_farm_validation():
    with pytest.raises(ValueError):
        farm.add_farm("", "Jalna", 5.0)
    with pytest.raises(ValueError):
        farm.add_farm("Farm", "Jalna", 0)


def test_add_crop_and_status():
    fid = farm.add_farm("Farm 1", "Jalna", 3.0)
    cid = farm.add_crop(fid, "Soybean", 2.0, dt.date(2026, 6, 20),
                        dt.date(2026, 10, 15))
    crops = farm.list_crops(farm_id=fid)
    assert crops[0]["crop_name"] == "Soybean"
    assert crops[0]["status"] == "Active"

    farm.update_crop_status(cid, "Harvested")
    assert farm.list_crops(status="Harvested")[0]["id"] == cid


def test_harvest_before_sowing_rejected():
    fid = farm.add_farm("Farm 1", "Jalna", 3.0)
    with pytest.raises(ValueError):
        farm.add_crop(fid, "Onion", 1.0, dt.date(2026, 6, 20), dt.date(2026, 6, 1))


def test_crop_needs_existing_farm():
    with pytest.raises(ValueError):
        farm.add_crop(999, "Sugarcane", 1.0, dt.date(2026, 6, 20))


def test_delete_farm_removes_crops():
    fid = farm.add_farm("Farm 1", "Jalna", 3.0)
    farm.add_crop(fid, "Tomato", 1.0, dt.date(2026, 6, 20))
    farm.delete_farm(fid)
    assert farm.list_crops() == []