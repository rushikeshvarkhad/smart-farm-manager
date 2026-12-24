"""Farm work log: irrigation, fertilizer, spraying, weeding, other."""
from contextlib import closing
from datetime import date

from database.db import get_connection

ACTIVITY_TYPES = ["Irrigation", "Fertilizer", "Spraying", "Weeding", "Other"]


def _to_iso(d):
    return d.isoformat() if isinstance(d, date) else str(d)


def add_activity(crop_id, activity_type, activity_date, notes=""):
    if activity_type not in ACTIVITY_TYPES:
        raise ValueError(f"Activity type must be one of: {ACTIVITY_TYPES}")

    with closing(get_connection()) as conn:
        if conn.execute("SELECT 1 FROM crops WHERE id = ?", (crop_id,)).fetchone() is None:
            raise ValueError("Crop not found. Please add a crop first.")
        with conn:
            cur = conn.execute(
                """INSERT INTO activities (crop_id, activity_type, activity_date, notes)
                   VALUES (?, ?, ?, ?)""",
                (crop_id, activity_type, _to_iso(activity_date), notes.strip()),
            )
            return cur.lastrowid


def list_activities(crop_id=None):
    """Return activities, newest first. Pass crop_id to filter by one crop."""
    query = """SELECT a.id, a.crop_id, c.crop_name, f.name AS farm_name,
                      a.activity_type, a.activity_date, a.notes
               FROM activities a
               JOIN crops c ON c.id = a.crop_id
               JOIN farms f ON f.id = c.farm_id
               WHERE 1=1"""
    params = []
    if crop_id is not None:
        query += " AND a.crop_id = ?"
        params.append(crop_id)
    query += " ORDER BY a.activity_date DESC, a.id DESC"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def delete_activity(activity_id):
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM activities WHERE id = ?", (activity_id,))