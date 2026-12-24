"""Home dashboard calculations: overview numbers, active crop cards, monthly expenses."""
from contextlib import closing
from datetime import date

from database.db import get_connection


def overview():
    """Return headline numbers for the Home page."""
    with closing(get_connection()) as conn:
        farms = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(area_acres), 0) AS acres FROM farms"
        ).fetchone()
        active = conn.execute(
            "SELECT COUNT(*) AS n FROM crops WHERE status = 'Active'"
        ).fetchone()
        expense = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses"
        ).fetchone()
        income = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM income"
        ).fetchone()

    total_expense = round(expense["total"], 2)
    total_income = round(income["total"], 2)
    return {
        "farm_count": farms["n"],
        "total_acres": round(farms["acres"], 2),
        "active_crops": active["n"],
        "total_expense": total_expense,
        "total_income": total_income,
        "profit": round(total_income - total_expense, 2),
    }


def active_crop_cards(today=None):
    """Return Active crops with days since sowing and days left to harvest.

    days_to_harvest is negative when the expected harvest date has passed,
    and None when no harvest date was entered.
    """
    today = today or date.today()
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """SELECT c.id, c.crop_name, c.area_acres, c.sowing_date,
                      c.expected_harvest_date, f.name AS farm_name
               FROM crops c JOIN farms f ON f.id = c.farm_id
               WHERE c.status = 'Active'
               ORDER BY c.sowing_date DESC, c.id DESC"""
        ).fetchall()

    cards = []
    for r in rows:
        d = dict(r)
        sowing = date.fromisoformat(d["sowing_date"])
        d["days_since_sowing"] = (today - sowing).days
        if d["expected_harvest_date"]:
            harvest = date.fromisoformat(d["expected_harvest_date"])
            d["days_to_harvest"] = (harvest - today).days
        else:
            d["days_to_harvest"] = None
        cards.append(d)
    return cards


def monthly_expenses():
    """Return [{'month': 'YYYY-MM', 'amount': total}] sorted by month."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """SELECT substr(expense_date, 1, 7) AS month, SUM(amount) AS total
               FROM expenses
               GROUP BY month
               ORDER BY month"""
        ).fetchall()
    return [{"month": r["month"], "amount": round(r["total"], 2)} for r in rows]