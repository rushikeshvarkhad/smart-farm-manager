"""Expense records: fertilizer, pesticide, spraying, irrigation, labour, etc."""
from contextlib import closing
from datetime import date

from database.db import get_connection

EXPENSE_CATEGORIES = [
    "Seeds",
    "Fertilizer",
    "Pesticide",
    "Spraying",
    "Irrigation",
    "Labour",
    "Tractor Rent",
    "Electricity",
    "Other",
]


def _to_iso(d):
    """Convert a date object to a YYYY-MM-DD string."""
    return d.isoformat() if isinstance(d, date) else str(d)


def add_expense(crop_id, category, amount, expense_date, description=""):
    if category not in EXPENSE_CATEGORIES:
        raise ValueError(f"Category must be one of: {EXPENSE_CATEGORIES}")
    if amount is None or amount <= 0:
        raise ValueError("Amount must be greater than 0.")

    with closing(get_connection()) as conn:
        if conn.execute("SELECT 1 FROM crops WHERE id = ?", (crop_id,)).fetchone() is None:
            raise ValueError("Crop not found. Please add a crop first.")
        with conn:
            cur = conn.execute(
                """INSERT INTO expenses
                   (crop_id, category, description, amount, expense_date)
                   VALUES (?, ?, ?, ?, ?)""",
                (crop_id, category, description.strip(), round(float(amount), 2),
                 _to_iso(expense_date)),
            )
            return cur.lastrowid


def list_expenses(crop_id=None):
    """Return expenses (newest first). Pass crop_id to filter by one crop."""
    query = """SELECT e.id, e.crop_id, c.crop_name, f.name AS farm_name,
                      e.category, e.description, e.amount, e.expense_date
               FROM expenses e
               JOIN crops c ON c.id = e.crop_id
               JOIN farms f ON f.id = c.farm_id
               WHERE 1=1"""
    params = []
    if crop_id is not None:
        query += " AND e.crop_id = ?"
        params.append(crop_id)
    query += " ORDER BY e.expense_date DESC, e.id DESC"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def delete_expense(expense_id):
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))