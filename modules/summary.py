"""Cost, income and profit/loss calculations."""
from contextlib import closing

from database.db import get_connection


def _build_summaries(crop_id=None, farm_id=None):
    query = """
        SELECT c.id AS crop_id,
               c.crop_name,
               f.name AS farm_name,
               c.area_acres,
               c.status,
               COALESCE((SELECT SUM(e.amount) FROM expenses e
                         WHERE e.crop_id = c.id), 0) AS total_expense,
               COALESCE((SELECT SUM(i.amount) FROM income i
                         WHERE i.crop_id = c.id), 0) AS total_income
        FROM crops c
        JOIN farms f ON f.id = c.farm_id
        WHERE 1=1"""
    params = []
    if crop_id is not None:
        query += " AND c.id = ?"
        params.append(crop_id)
    if farm_id is not None:
        query += " AND c.farm_id = ?"
        params.append(farm_id)
    query += " ORDER BY c.id"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()

    result = []
    for r in rows:
        d = dict(r)
        d["total_expense"] = round(d["total_expense"], 2)
        d["total_income"] = round(d["total_income"], 2)
        d["profit"] = round(d["total_income"] - d["total_expense"], 2)
        d["profit_per_acre"] = round(d["profit"] / d["area_acres"], 2)
        result.append(d)
    return result


def crop_summary(crop_id):
    """Summary dict for one crop. Raises ValueError if the crop does not exist."""
    rows = _build_summaries(crop_id=crop_id)
    if not rows:
        raise ValueError("Crop not found.")
    return rows[0]


def all_crop_summaries(farm_id=None):
    """List of summary dicts, one per crop. Pass farm_id to filter by one farm."""
    return _build_summaries(farm_id=farm_id)


def totals(summaries):
    """Add up a list of crop summaries into overall totals."""
    expense = round(sum(s["total_expense"] for s in summaries), 2)
    income = round(sum(s["total_income"] for s in summaries), 2)
    return {
        "total_expense": expense,
        "total_income": income,
        "profit": round(income - expense, 2),
    }


def expense_by_category(crop_id=None, farm_id=None):
    """Return {category: total_amount}. Filter by one crop, one farm, or neither (all)."""
    query = """SELECT e.category, SUM(e.amount) AS total
               FROM expenses e
               JOIN crops c ON c.id = e.crop_id
               WHERE 1=1"""
    params = []
    if crop_id is not None:
        query += " AND e.crop_id = ?"
        params.append(crop_id)
    if farm_id is not None:
        query += " AND c.farm_id = ?"
        params.append(farm_id)
    query += " GROUP BY e.category ORDER BY total DESC"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()
    return {r["category"]: round(r["total"], 2) for r in rows}