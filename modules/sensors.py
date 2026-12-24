"""Soil moisture readings.

SIMULATED: random numbers made by the program (Phase 4). NOT from a sensor.
REAL: raw ADC numbers sent by an ESP32 through the sensor API (Phase 5).
Real readings are stored as RAW numbers. Percent is calculated from your
own calibration and is a RELATIVE value, not a laboratory measurement.
"""
import random
from contextlib import closing
from datetime import datetime, timezone

from database.db import get_connection

# Placeholder thresholds. Real values must be found by calibrating YOUR sensor in YOUR soil.
DRY_BELOW = 30.0
WET_ABOVE = 60.0

ADC_MAX = 4095  # ESP32 12-bit ADC

REAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS real_readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sensor_id   TEXT NOT NULL,
    raw_value   INTEGER NOT NULL CHECK (raw_value >= 0 AND raw_value <= 4095),
    recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sensor_calibration (
    sensor_id  TEXT PRIMARY KEY,
    dry_raw    INTEGER NOT NULL,
    wet_raw    INTEGER NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def classify(moisture_percent):
    if moisture_percent < DRY_BELOW:
        return "Dry"
    if moisture_percent > WET_ABOVE:
        return "Wet"
    return "OK"


# ======================= SIMULATED (Phase 4) =======================
def generate_simulated_reading(sensor_id="SIM-1"):
    """Create ONE fake reading (random walk) and save it as SIMULATED."""
    with closing(get_connection()) as conn:
        last = conn.execute(
            """SELECT moisture_percent FROM sensor_readings
               WHERE sensor_id = ? AND source = 'SIMULATED'
               ORDER BY id DESC LIMIT 1""",
            (sensor_id,),
        ).fetchone()
        base = last["moisture_percent"] if last else 45.0
        value = round(min(95.0, max(5.0, base + random.uniform(-8.0, 4.0))), 1)
        with conn:
            conn.execute(
                """INSERT INTO sensor_readings (sensor_id, moisture_percent, source)
                   VALUES (?, ?, 'SIMULATED')""",
                (sensor_id, value),
            )
    return value


def list_readings(limit=100):
    """Newest first. Each row has a 'source' column (SIMULATED or REAL)."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """SELECT id, sensor_id, moisture_percent, source, recorded_at
               FROM sensor_readings ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_simulated_readings():
    """Remove only the fake readings."""
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM sensor_readings WHERE source = 'SIMULATED'")


# ======================= REAL (Phase 5) =======================
def _connect():
    """Connection that also makes sure the REAL tables exist."""
    conn = get_connection()
    conn.executescript(REAL_SCHEMA)
    return conn


def _check_raw(raw_value):
    try:
        raw = int(raw_value)
    except (TypeError, ValueError):
        raise ValueError("Raw value must be a whole number.")
    if not 0 <= raw <= ADC_MAX:
        raise ValueError(f"Raw value must be between 0 and {ADC_MAX}.")
    return raw


def save_real_reading(sensor_id, raw_value):
    """Save ONE raw reading that came from a real device."""
    sensor_id = (sensor_id or "").strip()
    if not sensor_id:
        raise ValueError("Sensor id cannot be empty.")
    raw = _check_raw(raw_value)
    with closing(_connect()) as conn:
        with conn:
            cur = conn.execute(
                "INSERT INTO real_readings (sensor_id, raw_value) VALUES (?, ?)",
                (sensor_id, raw),
            )
            return cur.lastrowid


def set_calibration(sensor_id, dry_raw, wet_raw):
    """Save the raw value measured when DRY and when WET.

    A capacitive sensor gives a HIGHER number when dry and a LOWER number when wet,
    so dry_raw must be greater than wet_raw.
    """
    sensor_id = (sensor_id or "").strip()
    if not sensor_id:
        raise ValueError("Sensor id cannot be empty.")
    dry = _check_raw(dry_raw)
    wet = _check_raw(wet_raw)
    if dry <= wet:
        raise ValueError("DRY value must be greater than WET value for this sensor type. "
                         "Re-measure both.")
    with closing(_connect()) as conn:
        with conn:
            conn.execute(
                """INSERT INTO sensor_calibration (sensor_id, dry_raw, wet_raw)
                   VALUES (?, ?, ?)
                   ON CONFLICT(sensor_id) DO UPDATE SET
                       dry_raw = excluded.dry_raw,
                       wet_raw = excluded.wet_raw,
                       updated_at = CURRENT_TIMESTAMP""",
                (sensor_id, dry, wet),
            )


def get_calibration(sensor_id):
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT * FROM sensor_calibration WHERE sensor_id = ?", (sensor_id,)
        ).fetchone()
    return dict(row) if row else None


def raw_to_percent(raw, dry_raw, wet_raw):
    """Relative moisture: 0 = as dry as your DRY point, 100 = as wet as your WET point."""
    pct = (dry_raw - raw) / (dry_raw - wet_raw) * 100.0
    return round(min(100.0, max(0.0, pct)), 1)


def real_sensor_ids():
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT DISTINCT sensor_id FROM real_readings ORDER BY sensor_id"
        ).fetchall()
    return [r["sensor_id"] for r in rows]


def list_real_readings(limit=100, sensor_id=None):
    """Newest first. moisture_percent is None until the sensor is calibrated."""
    query = "SELECT id, sensor_id, raw_value, recorded_at FROM real_readings"
    params = []
    if sensor_id is not None:
        query += " WHERE sensor_id = ?"
        params.append(sensor_id)
    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with closing(_connect()) as conn:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
        cals = {r["sensor_id"]: dict(r)
                for r in conn.execute("SELECT * FROM sensor_calibration").fetchall()}

    for r in rows:
        cal = cals.get(r["sensor_id"])
        r["source"] = "REAL"
        r["moisture_percent"] = (
            raw_to_percent(r["raw_value"], cal["dry_raw"], cal["wet_raw"]) if cal else None
        )
    return rows


def delete_real_readings(sensor_id):
    """Delete all readings of ONE sensor id. Returns how many were deleted."""
    with closing(_connect()) as conn:
        with conn:
            cur = conn.execute("DELETE FROM real_readings WHERE sensor_id = ?", (sensor_id,))
            return cur.rowcount


def minutes_since(timestamp_utc, now=None):
    """Minutes since a 'YYYY-MM-DD HH:MM:SS' UTC timestamp (as saved by SQLite)."""
    then = datetime.strptime(timestamp_utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - then).total_seconds() / 60.0