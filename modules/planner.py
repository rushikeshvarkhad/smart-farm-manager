"""Rule-based irrigation reminders and fertilizer schedule.

IMPORTANT: These are simple date calculations from CSV files you can edit.
They do NOT use sensors, rainfall or soil tests. Verify fertilizer quantities
with your Soil Health Card / local KVK / agriculture officer.
"""
import csv
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from database.db import get_connection

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
IRRIGATION_CSV = DATA_DIR / "irrigation_intervals.csv"
FERTILIZER_CSV = DATA_DIR / "fertilizer_plan.csv"


def _read_csv(path):
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _key(name):
    return (name or "").strip().lower()


def _irrigation_intervals():
    """Return {crop_name_lowercase: interval_days}. Bad rows are skipped."""
    result = {}
    for row in _read_csv(IRRIGATION_CSV):
        try:
            result[_key(row["crop_name"])] = int(row["interval_days"])
        except (KeyError, ValueError, TypeError):
            continue
    return result


def _fertilizer_stages():
    """Return {crop_name_lowercase: [stage dicts sorted by days_after_sowing]}."""
    result = {}
    for row in _read_csv(FERTILIZER_CSV):
        try:
            stage = {
                "stage": row["stage"].strip(),
                "days_after_sowing": int(row["days_after_sowing"]),
                "guidance": (row.get("guidance") or "").strip(),
            }
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        result.setdefault(_key(row["crop_name"]), []).append(stage)
    for stages in result.values():
        stages.sort(key=lambda s: s["days_after_sowing"])
    return result


def _status(days_left):
    if days_left < 0:
        return "Overdue"
    if days_left == 0:
        return "Due today"
    return "Upcoming"


def irrigation_reminders(today=None):
    """One row per Active crop: next irrigation date based on the last logged irrigation.

    If no irrigation is logged, the sowing date is used as the starting point.
    """
    today = today or date.today()
    intervals = _irrigation_intervals()

    with closing(get_connection()) as conn:
        rows = conn.execute(
            """SELECT c.id, c.crop_name, c.sowing_date, f.name AS farm_name,
                      (SELECT MAX(a.activity_date) FROM activities a
                       WHERE a.crop_id = c.id AND a.activity_type = 'Irrigation')
                      AS last_irrigation
               FROM crops c JOIN farms f ON f.id = c.farm_id
               WHERE c.status = 'Active'
               ORDER BY c.id"""
        ).fetchall()

    result = []
    for r in rows:
        basis = "Work Log" if r["last_irrigation"] else "Sowing date"
        last = date.fromisoformat(r["last_irrigation"] or r["sowing_date"])
        interval = intervals.get(_key(r["crop_name"]))

        if interval is None:
            next_due, days_left, status = None, None, "No plan data"
        else:
            next_due = last + timedelta(days=interval)
            days_left = (next_due - today).days
            status = _status(days_left)

        result.append({
            "crop_id": r["id"],
            "crop_name": r["crop_name"],
            "farm_name": r["farm_name"],
            "last_date": last.isoformat(),
            "basis": basis,
            "interval_days": interval,
            "next_due": next_due.isoformat() if next_due else None,
            "days_left": days_left,
            "status": status,
        })
    return result


def fertilizer_schedule(today=None):
    """Schedule stages for every Active crop.

    The number of 'Fertilizer' entries in the Work Log for a crop is taken as
    the number of stages completed (first N stages are marked Done).
    """
    today = today or date.today()
    stages_by_crop = _fertilizer_stages()

    with closing(get_connection()) as conn:
        crops = conn.execute(
            """SELECT c.id, c.crop_name, c.sowing_date, f.name AS farm_name
               FROM crops c JOIN farms f ON f.id = c.farm_id
               WHERE c.status = 'Active' ORDER BY c.id"""
        ).fetchall()
        counts = {
            r["crop_id"]: r["n"]
            for r in conn.execute(
                """SELECT crop_id, COUNT(*) AS n FROM activities
                   WHERE activity_type = 'Fertilizer' GROUP BY crop_id"""
            ).fetchall()
        }

    result = []
    for c in crops:
        stages = stages_by_crop.get(_key(c["crop_name"]), [])
        done_count = counts.get(c["id"], 0)
        sowing = date.fromisoformat(c["sowing_date"])
        for idx, s in enumerate(stages):
            due = sowing + timedelta(days=s["days_after_sowing"])
            days_left = (due - today).days
            result.append({
                "crop_id": c["id"],
                "crop_name": c["crop_name"],
                "farm_name": c["farm_name"],
                "stage": s["stage"],
                "due_date": due.isoformat(),
                "days_left": days_left,
                "status": "Done" if idx < done_count else _status(days_left),
                "guidance": s["guidance"],
            })
    return result