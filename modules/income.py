"""Income records: quantity sold (quintal) x rate per quintal."""
from contextlib import closing
from datetime import date

from database.db import get_connection


def _to_iso(d):
    """Convert a date object to a YYYY-MM-DD string."""
    return d.isoformat() if isinstance(d, date) else str(d)


def add_income(crop_id, quantity_qtl, rate_per_qtl, income_date, notes=""):
    """Save one sale. Total amount = quantity x rate (calculated automatically)."""
    if quantity_qtl is None or quantity_qtl <= 0:
        raise ValueError("Quantity must be greater than 0.")
    if rate_per_qtl is None or rate_per_qtl <= 0:
        raise ValueError("Rate must be greater than 0.")

    amount = round(float(quantity_qtl) * float(rate_per_qtl), 2)

    with closing(get_connection()) as conn:
        if conn.execute("SELECT 1 FROM crops WHERE id = ?", (crop_id,)).fetchone() is None:
            raise ValueError("Crop not found. Please add a crop first.")
        with conn:
            cur = conn.execute(
                """INSERT INTO income
                   (crop_id, quantity_qtl, rate_per_qtl, amount, income_date, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (crop_id, float(quantity_qtl), float(rate_per_qtl), amount,
                 _to_iso(income_date), notes.strip()),
            )
            return cur.lastrowid


def list_income(crop_id=None):
    """Return income records (newest first). Pass crop_id to filter by one crop."""
    query = """SELECT i.id, i.crop_id, c.crop_name, f.name AS farm_name,
                      i.quantity_qtl, i.rate_per_qtl, i.amount,
                      i.income_date, i.notes
               FROM income i
               JOIN crops c ON c.id = i.crop_id
               JOIN farms f ON f.id = c.farm_id
               WHERE 1=1"""
    params = []
    if crop_id is not None:
        query += " AND i.crop_id = ?"
        params.append(crop_id)
    query += " ORDER BY i.income_date DESC, i.id DESC"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def delete_income(income_id):
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM income WHERE id = ?", (income_id,))