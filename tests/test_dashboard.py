import datetime as dt
import pytest

from database import db
from modules import dashboard, expenses, farm, income


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Use a fresh temporary database for every test (real farm.db is untouched)."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def test_overview_totals():
    f1 = farm.add_farm("Farm 1", "Jalna", 5.0)
    farm.add_farm("Farm 2", "Jalna", 3.0)
    c1 = farm.add_crop(f1, "Soybean", 2.0, dt.date(2026, 6, 20))
    c2 = farm.add_crop(f1, "Onion", 1.0, dt.date(2026, 6, 20))
    farm.update_crop_status(c2, "Harvested")
    expenses.add_expense(c1, "Seeds", 1000, dt.date(2026, 6, 20))
    income.add_income(c1, 5, 4000, dt.date(2026, 10, 20))

    ov = dashboard.overview()
    assert ov == {
        "farm_count": 2,
        "total_acres": 8.0,
        "active_crops": 1,
        "total_expense": 1000.0,
        "total_income": 20000.0,
        "profit": 19000.0,
    }


def test_overview_empty_database():
    ov = dashboard.overview()
    assert ov["farm_count"] == 0
    assert ov["profit"] == 0


def test_active_crop_cards_days():
    f = farm.add_farm("Farm 1", "Jalna", 5.0)
    farm.add_crop(f, "Soybean", 2.0, dt.date(2026, 6, 20), dt.date(2026, 10, 25))
    today = dt.date(2026, 10, 17)

    cards = dashboard.active_crop_cards(today=today)
    assert len(cards) == 1
    assert cards[0]["days_since_sowing"] == (today - dt.date(2026, 6, 20)).days
    assert cards[0]["days_to_harvest"] == 8


def test_active_crop_cards_overdue_and_missing_date():
    f = farm.add_farm("Farm 1", "Jalna", 5.0)
    farm.add_crop(f, "Tomato", 1.0, dt.date(2026, 6, 1), dt.date(2026, 10, 10))
    farm.add_crop(f, "Onion", 1.0, dt.date(2026, 7, 1), None)
    today = dt.date(2026, 10, 17)

    by_name = {c["crop_name"]: c for c in dashboard.active_crop_cards(today=today)}
    assert by_name["Tomato"]["days_to_harvest"] == -7
    assert by_name["Onion"]["days_to_harvest"] is None


def test_monthly_expenses():
    f = farm.add_farm("Farm 1", "Jalna", 5.0)
    c = farm.add_crop(f, "Soybean", 2.0, dt.date(2026, 6, 20))
    expenses.add_expense(c, "Fertilizer", 1000, dt.date(2026, 7, 1))
    expenses.add_expense(c, "Fertilizer", 500, dt.date(2026, 7, 20))
    expenses.add_expense(c, "Pesticide", 700, dt.date(2026, 8, 1))

    assert dashboard.monthly_expenses() == [
        {"month": "2026-07", "amount": 1500.0},
        {"month": "2026-08", "amount": 700.0},
    ]