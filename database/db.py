"""SQLite database connection and table creation.

Each logged-in user works on their OWN database file. The file is chosen per
session with set_user_db(). Accounts and login sessions live in the shared
main file (DB_PATH) and are opened with get_connection(shared=True).
"""
import contextvars
import sqlite3
from contextlib import closing
from pathlib import Path

# The main farm.db file (owner's data + accounts) lives in this folder
DB_PATH = Path(__file__).parent / "farm.db"

# Database file of the currently logged-in user (None = use DB_PATH)
_current_path = contextvars.ContextVar("current_db_path", default=None)

SCHEMA = """
CREATE TABLE IF NOT EXISTS farms (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    location        TEXT,
    area_acres      REAL NOT NULL CHECK (area_acres > 0),
    soil_type       TEXT,
    water_source    TEXT,
    irrigation_type TEXT DEFAULT 'Drip',
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS crops (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    farm_id                INTEGER NOT NULL,
    crop_name              TEXT NOT NULL,
    variety                TEXT,
    area_acres             REAL NOT NULL CHECK (area_acres > 0),
    sowing_date            TEXT NOT NULL,
    expected_harvest_date  TEXT,
    status                 TEXT DEFAULT 'Active',
    notes                  TEXT,
    created_at             TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (farm_id) REFERENCES farms(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expenses (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id      INTEGER NOT NULL,
    category     TEXT NOT NULL,
    description  TEXT,
    amount       REAL NOT NULL CHECK (amount >= 0),
    expense_date TEXT NOT NULL,
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS income (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id       INTEGER NOT NULL,
    quantity_qtl  REAL NOT NULL CHECK (quantity_qtl >= 0),
    rate_per_qtl  REAL NOT NULL CHECK (rate_per_qtl >= 0),
    amount        REAL NOT NULL,
    income_date   TEXT NOT NULL,
    notes         TEXT,
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS activities (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    crop_id        INTEGER NOT NULL,
    activity_type  TEXT NOT NULL,
    activity_date  TEXT NOT NULL,
    notes          TEXT,
    created_at     TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (crop_id) REFERENCES crops(id) ON DELETE CASCADE
);

-- source is 'SIMULATED' or 'REAL'
CREATE TABLE IF NOT EXISTS sensor_readings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    sensor_id        TEXT NOT NULL,
    moisture_percent REAL NOT NULL,
    source           TEXT NOT NULL CHECK (source IN ('SIMULATED', 'REAL')),
    recorded_at      TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def set_user_db(path):
    """Choose which database file this session uses. Pass None to reset."""
    _current_path.set(Path(path) if path else None)


def get_connection(shared=False):
    """Return a new database connection (foreign keys ON, rows behave like dicts).

    shared=True always opens the main file (accounts and login sessions).
    shared=False opens the current user's file (farm data).
    """
    path = DB_PATH if shared else (_current_path.get() or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables in the current user's file if they do not exist."""
    with closing(get_connection()) as conn:
        conn.executescript(SCHEMA)
        conn.commit()