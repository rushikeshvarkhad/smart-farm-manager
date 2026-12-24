import datetime as dt
import pytest

from database import db
from modules import expenses, farm, income, summary


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Use a fresh temporary database for every test (real farm.db is untouched)."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def make_crop(area=2.0):
    fid = farm.add_farm("Test Farm", "Jalna", 5.0)
    return farm.add_crop(fid, "Soybean", area, dt.date(2026, 6, 20))


def test_add_and_list_expense():
    cid = make_crop()
    expenses.add_expense(cid, "Fertilizer", 1500, dt.date(2026, 7, 1), "Urea")
    rows = expenses.list_expenses(crop_id=cid)
    assert len(rows) == 1
    assert rows[0]["category"] == "Fertilizer"
    assert rows[0]["amount"] == 1500.0


def test_expense_validation():
    cid = make_crop()
    with pytest.raises(ValueError):
        expenses.add_expense(cid, "Magic", 100, dt.date(2026, 7, 1))
    with pytest.raises(ValueError):
        expenses.add_expense(cid, "Labour", 0, dt.date(2026, 7, 1))


def test_expense_needs_existing_crop():
    with pytest.raises(ValueError):
        expenses.add_expense(999, "Labour", 100, dt.date(2026, 7, 1))


def test_income_amount_calculated():
    cid = make_crop()
    income.add_income(cid, 10, 4500, dt.date(2026, 10, 20))
    rows = income.list_income(crop_id=cid)
    assert rows[0]["amount"] == 45000.0


def test_income_validation():
    cid = make_crop()
    with pytest.raises(ValueError):
        income.add_income(cid, 0, 4500, dt.date(2026, 10, 20))
    with pytest.raises(ValueError):
        income.add_income(cid, 10, 0, dt.date(2026, 10, 20))


def test_profit_calculation():
    cid = make_crop(area=2.0)
    expenses.add_expense(cid, "Seeds", 5000, dt.date(2026, 6, 20))
    expenses.add_expense(cid, "Labour", 2500.50, dt.date(2026, 7, 5))
    income.add_income(cid, 10, 4500, dt.date(2026, 10, 20))

    s = summary.crop_summary(cid)
    assert s["total_expense"] == 7500.50
    assert s["total_income"] == 45000.0
    assert s["profit"] == 37499.50
    assert s["profit_per_acre"] == 18749.75


def test_loss_when_no_income():
    cid = make_crop()
    expenses.add_expense(cid, "Seeds", 3000, dt.date(2026, 6, 20))
    s = summary.crop_summary(cid)
    assert s["total_income"] == 0
    assert s["profit"] == -3000.0


def test_expense_by_category():
    cid = make_crop()
    expenses.add_expense(cid, "Fertilizer", 1000, dt.date(2026, 7, 1))
    expenses.add_expense(cid, "Fertilizer", 500, dt.date(2026, 7, 20))
    expenses.add_expense(cid, "Pesticide", 700, dt.date(2026, 8, 1))
    result = summary.expense_by_category(cid)
    assert result == {"Fertilizer": 1500.0, "Pesticide": 700.0}


def test_deleting_crop_removes_expenses_and_income():
    cid = make_crop()
    expenses.add_expense(cid, "Seeds", 1000, dt.date(2026, 6, 20))
    income.add_income(cid, 5, 4000, dt.date(2026, 10, 20))
    farm.delete_crop(cid)
    assert expenses.list_expenses() == []
    assert income.list_income() == []


def test_farm_wise_totals():
    f1 = farm.add_farm("Farm 1", "Jalna", 5.0)
    f2 = farm.add_farm("Farm 2", "Jalna", 5.0)
    c1 = farm.add_crop(f1, "Soybean", 2.0, dt.date(2026, 6, 20))
    c2 = farm.add_crop(f2, "Onion", 1.0, dt.date(2026, 6, 20))
    expenses.add_expense(c1, "Seeds", 1000, dt.date(2026, 6, 20))
    expenses.add_expense(c2, "Seeds", 400, dt.date(2026, 6, 20))
    income.add_income(c1, 5, 4000, dt.date(2026, 10, 20))

    t1 = summary.totals(summary.all_crop_summaries(farm_id=f1))
    assert t1 == {"total_expense": 1000.0, "total_income": 20000.0, "profit": 19000.0}

    t2 = summary.totals(summary.all_crop_summaries(farm_id=f2))
    assert t2["profit"] == -400.0

    assert summary.expense_by_category(farm_id=f1) == {"Seeds": 1000.0}