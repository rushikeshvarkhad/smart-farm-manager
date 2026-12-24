"""Farm and crop management."""
from contextlib import closing
from datetime import date

from database.db import get_connection

CROP_STATUSES = ["Active", "Harvested", "Cancelled"]


def _to_iso(d):
    """Convert a date object to a YYYY-MM-DD string."""
    if d is None:
        return None
    return d.isoformat() if isinstance(d, date) else str(d)


# ---------- Farms ----------
def add_farm(name, location, area_acres, soil_type="", water_source="",
             irrigation_type="Drip"):
    name = (name or "").strip()
    if not name:
        raise ValueError("Farm name cannot be empty.")
    if area_acres is None or area_acres <= 0:
        raise ValueError("Area must be greater than 0.")

    with closing(get_connection()) as conn:
        with conn:  # auto-commit on success
            cur = conn.execute(
                """INSERT INTO farms
                   (name, location, area_acres, soil_type, water_source, irrigation_type)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (name, location.strip(), float(area_acres),
                 soil_type.strip(), water_source.strip(), irrigation_type),
            )
            return cur.lastrowid


def list_farms():
    with closing(get_connection()) as conn:
        rows = conn.execute("SELECT * FROM farms ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def delete_farm(farm_id):
    """Delete a farm and all its crops and records (CASCADE)."""
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM farms WHERE id = ?", (farm_id,))


# ---------- Crops ----------
def add_crop(farm_id, crop_name, area_acres, sowing_date,
             expected_harvest_date=None, variety="", notes=""):
    crop_name = (crop_name or "").strip()
    if not crop_name:
        raise ValueError("Crop name cannot be empty.")
    if area_acres is None or area_acres <= 0:
        raise ValueError("Crop area must be greater than 0.")
    if expected_harvest_date and expected_harvest_date < sowing_date:
        raise ValueError("Harvest date cannot be before the sowing date.")

    with closing(get_connection()) as conn:
        if conn.execute("SELECT 1 FROM farms WHERE id = ?", (farm_id,)).fetchone() is None:
            raise ValueError("Farm not found. Please add a farm first.")
        with conn:
            cur = conn.execute(
                """INSERT INTO crops
                   (farm_id, crop_name, variety, area_acres, sowing_date,
                    expected_harvest_date, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (farm_id, crop_name, variety.strip(), float(area_acres),
                 _to_iso(sowing_date), _to_iso(expected_harvest_date), notes.strip()),
            )
            return cur.lastrowid


def list_crops(farm_id=None, status=None):
    query = """SELECT c.*, f.name AS farm_name
               FROM crops c JOIN farms f ON f.id = c.farm_id WHERE 1=1"""
    params = []
    if farm_id is not None:
        query += " AND c.farm_id = ?"
        params.append(farm_id)
    if status is not None:
        query += " AND c.status = ?"
        params.append(status)
    query += " ORDER BY c.sowing_date DESC"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def update_crop_status(crop_id, status):
    if status not in CROP_STATUSES:
        raise ValueError(f"Status must be one of: {CROP_STATUSES}")
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("UPDATE crops SET status = ? WHERE id = ?", (status, crop_id))


def delete_crop(crop_id):
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM crops WHERE id = ?", (crop_id,))